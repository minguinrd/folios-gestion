from flask import (Blueprint, current_app, flash, jsonify, redirect, render_template,
                   request, url_for)
from flask_login import login_required
from app.services.memos import centro_y_memo
from app.models.folio import Folio
from app.models.tipo_certificado import TipoCertificado
from app.models.centro import Centro
from sqlalchemy import and_, or_
from app.extensions import db
from app.services.excel import descarga_hojas
from app.services.kpis import conteos_folios
from app.services.queries import (anio_solicitado, anios_con_folios, con_relaciones,
                                  filtrar_folios)
from app.services.pdf import pdf_de_plantilla
from app.utils import MIME_PDF, descarga, dmy

reportes_bp = Blueprint('reportes', __name__, url_prefix='/reportes')


def _filtros():
    """(año, tipo, centro, estado) de los filtros GET del reporte."""
    return (anio_solicitado(), request.args.get('tipoCert', type=int),
            request.args.get('centroId', type=int), request.args.get('estado'))


# Lote de filas por viaje a la DB en los exports: la memoria del worker queda
# acotada aunque el reporte tenga decenas de miles de folios.
LOTE_EXPORT = 1000


def _folios_por_lotes(query):
    """Itera los folios de `query` en orden (folio, id), LOTE_EXPORT por consulta.

    Paginación por clave (keyset), no yield_per: en MariaDB/PyMySQL yield_per
    abre un cursor sin buffer y las consultas de selectinload de cada lote
    corren en la MISMA conexión, lo que descarta el resto del stream ("Previous
    unbuffered result was left incomplete") — el export salía con solo el
    primer lote. SQLite (tests) no reproduce el corte.
    """
    ultimo = None
    while True:
        lote_q = query
        if ultimo is not None:
            folio, fid = ultimo
            lote_q = lote_q.filter(or_(
                Folio.folio > folio,
                and_(Folio.folio == folio, Folio.id > fid)))
        lote = lote_q.order_by(Folio.folio, Folio.id).limit(LOTE_EXPORT).all()
        yield from lote
        if len(lote) < LOTE_EXPORT:
            return
        ultimo = (lote[-1].folio, lote[-1].id)
        # Suelta los folios del lote ya escrito: sin esto el identity map los
        # retiene todos hasta el fin del request. Solo los folios: expunge_all
        # también desligaría al usuario logueado (current_user).
        for f in lote:
            db.session.expunge(f)


@reportes_bp.route('/')
@login_required
def index():
    tipos = TipoCertificado.query.filter_by(activo=True).order_by(TipoCertificado.name).all()
    centros = Centro.query.filter_by(activo=True).order_by(Centro.name).all()

    # El form es GET: al recargar hay que respetar lo elegido en todos los selects.
    anio, tipo_id, centro_id, estado = _filtros()

    return render_template('reportes/index.html',
        folios=[],
        tipos=tipos,
        anios=anios_con_folios(),
        centros=centros,
        current_anio=anio,
        current_tipo=tipo_id,
        current_centro=centro_id,
        current_estado=estado or None
    )


@reportes_bp.route('/api/data')
@login_required
def api_data():
    filtros = _filtros()
    page = request.args.get('page', 1, type=int)
    per_page = min(max(request.args.get('per_page', 50, type=int), 1), 200)

    query = filtrar_folios(Folio.query, *filtros)
    stats = conteos_folios(query)  # misma base que la tabla: las tarjetas cambian con el filtro
    pagination = con_relaciones(query).order_by(Folio.folio, Folio.id).paginate(page=page, per_page=per_page, error_out=False)

    folios_data = []
    for f in pagination.items:
        centro, memo = centro_y_memo(f)
        folios_data.append({
            'folio': f.folio,
            'tipo_nombre': f.tipo_cert.name if f.tipo_cert else '',
            'tipo_color': f.tipo_cert.color if f.tipo_cert else '#0D6EFD',
            'anioCert': f.anioCert,
            'centro': centro or None,
            'memo': memo or None,
            'estado': f.estado,
            'digitado': f.digitado,
            'escaneado': f.escaneado,
            'nulo': f.nulo,
            'fechaEntrega': dmy(f.entrega and f.entrega.fechaEntrega, None),
            'entregado_por': f.entrega.usuario.username if f.entrega and f.entrega.usuario else None,
            'fechaDevolucion': dmy(f.devolucion and f.devolucion.fechaDevolucion, None),
            'recibido_por': f.devolucion.usuario.username if f.devolucion and f.devolucion.usuario else None,
        })

    return jsonify({
        'folios': folios_data,
        'stats': stats,
        'pagination': {
            'page': pagination.page,
            'pages': pagination.pages,
            'total': pagination.total,
            'has_next': pagination.has_next,
            'has_prev': pagination.has_prev,
            'next_num': pagination.next_num,
            'prev_num': pagination.prev_num,
        }
    })


# Columnas compartidas entre el PDF y el Excel del reporte: el mismo
# reporte no puede cambiar de orden ni de contenido según el formato
# (auditoría UI/UX: 12 columnas en Excel, 11 y otro orden en el PDF).
# "Entregado a" = EntregaFolio.recibidoPor (persona del centro); no confundir
# con "Recibido Por", el usuario que registró la devolución.
COLUMNAS_REPORTE = [
    'Folio', 'Tipo Certificado', 'Año', 'Centro', 'Estado',
    'Digitado', 'Escaneado', 'Nulo',
    'Fecha Entrega', 'Entregado por', 'Entregado a',
    'Fecha Devolución', 'Recibido Por', 'Memo',
]


def fila_reporte(f):
    """Valores de una fila en orden COLUMNAS_REPORTE; idénticos en PDF y Excel."""
    entrega = f.entrega
    devolucion = f.devolucion
    centro, memo = centro_y_memo(f)
    return [
        f.folio,
        f.tipo_cert.name if f.tipo_cert else '',
        f.anioCert,
        centro,
        f.estado,
        'Sí' if f.digitado else 'No',
        'Sí' if f.escaneado else 'No',
        'Sí' if f.nulo else 'No',
        dmy(entrega and entrega.fechaEntrega),
        entrega.usuario.username if entrega and entrega.usuario else '-',
        entrega.recibidoPor if entrega and entrega.recibidoPor else '-',
        dmy(devolucion and devolucion.fechaDevolucion),
        devolucion.usuario.username if devolucion and devolucion.usuario else '-',
        memo or '-',
    ]


@reportes_bp.route('/export/excel')
@login_required
def export_excel():
    filtros = _filtros()
    return respuesta_excel(filtrar_folios(Folio.query, *filtros), filtros[0])


def respuesta_excel(query, anio, columnas=None, fila=None, nombre='folios', hoja='Folios',
                    titulo='Reporte de Folios', opciones=()):
    """Excel de los folios de `query` (Reportes, listado de Folios, Datos de defunción).

    `columnas`/`fila` default COLUMNAS_REPORTE/fila_reporte; `opciones` son
    loaders extra para lo que lea `fila`.
    """
    columnas = columnas or COLUMNAS_REPORTE
    fila = fila or fila_reporte
    folios = _folios_por_lotes(con_relaciones(query).options(*opciones))
    etiqueta = anio or 'Todos'
    return descarga_hojas(
        f'{nombre}_{anio or "todos"}.xlsx',
        (f'{hoja} {etiqueta}', columnas, map(fila, folios), f'{titulo} - Año {etiqueta}'))


@reportes_bp.route('/export/pdf')
@login_required
def export_pdf():
    filtros = _filtros()
    return respuesta_pdf(filtrar_folios(Folio.query, *filtros), filtros[0],
                         url_for('reportes.index'))


def respuesta_pdf(query, anio, volver, columnas=None, fila=None, nombre='folios',
                  titulo='Reporte de Folios', opciones=()):
    """PDF de los folios de `query`; si excede el tope redirige a `volver`."""
    columnas = columnas or COLUMNAS_REPORTE
    fila = fila or fila_reporte

    # WeasyPrint arma todo el documento en memoria: decenas de miles de filas
    # superan el timeout de gunicorn (120 s) y la RAM del worker.
    maximo = current_app.config.get('REPORTE_PDF_MAX_FILAS', 5000)
    total = query.count()
    if total > maximo:
        flash(f'El reporte tiene {total} folios y el PDF admite hasta {maximo}. '
              'Aplique más filtros o descargue el Excel.', 'warning')
        return redirect(volver)
    folios = con_relaciones(query).options(*opciones).order_by(Folio.folio, Folio.id).all()

    pdf = pdf_de_plantilla('pdf/tabla.html', f'{titulo} - Año {anio or "Todos"}',
                           columnas=columnas, filas=[fila(f) for f in folios])
    return descarga(pdf, MIME_PDF, f'{nombre}_{anio or "todos"}.pdf')
