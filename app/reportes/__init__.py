from flask import (Blueprint, current_app, flash, jsonify, make_response,
                   redirect, render_template, request, url_for)
from flask_login import login_required
from app.models.memo import Memo
from app.services.memos import centro_y_memo
from app.models.folio import ESTADOS_ENTREGABLES, Folio
from app.models.entrega_folio import EntregaFolio
from app.models.devolucion_folio import DevolucionFolio
from app.models.tipo_certificado import TipoCertificado
from app.models.centro import Centro
from sqlalchemy import and_, or_
from sqlalchemy.orm import selectinload
from app.extensions import db
from app.services.excel import celda_segura
from app.services.kpis import conteos_folios
from app.services.queries import anio_solicitado, anios_con_folios
from app.services.pdf import encabezado_pdf
from markupsafe import escape
from datetime import datetime
from io import BytesIO

reportes_bp = Blueprint('reportes', __name__, url_prefix='/reportes')


def _build_query(anio=None, tipo_id=None, centro_id=None, estado=None):
    query = Folio.query

    if anio:
        query = query.filter(Folio.anioCert == anio)

    if tipo_id:
        query = query.filter(Folio.tipoCert_id == tipo_id)

    if centro_id:
        query = query.join(EntregaFolio, Folio.entrega).filter(EntregaFolio.centroId == centro_id)

    if estado:
        if estado == 'nulo':
            query = query.filter(Folio.nulo == True)
        else:
            # «Disponible» incluye los devueltos vacíos (igual que los KPIs).
            query = query.filter(Folio.estado.in_(
                ESTADOS_ENTREGABLES if estado == 'disponible' else (estado,)),
                Folio.nulo == False)

    return query


def _get_stats(anio=None, tipo_id=None, centro_id=None, estado=None):
    """Misma base que la tabla: si el filtro cambia, las tarjetas cambian."""
    return conteos_folios(_build_query(anio, tipo_id, centro_id, estado))


# Lote de filas por viaje a la DB en los exports: la memoria del worker queda
# acotada aunque el reporte tenga decenas de miles de folios.
LOTE_EXPORT = 1000
# Ancho fijo de columna del Excel (write_only no permite medir el contenido).
ANCHO_MIN_COLUMNA = 12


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


def _add_eager_loading(query):
    return query.options(
        selectinload(Folio.tipo_cert),
        selectinload(Folio.entrega)
            .selectinload(EntregaFolio.centro),
        selectinload(Folio.entrega)
            .selectinload(EntregaFolio.usuario),
        selectinload(Folio.devolucion)
            .selectinload(DevolucionFolio.centro),
        selectinload(Folio.devolucion)
            .selectinload(DevolucionFolio.usuario),
        selectinload(Folio.memo).selectinload(Memo.centro),
    )


@reportes_bp.route('/')
@login_required
def index():
    tipos = TipoCertificado.query.filter_by(activo=True).order_by(TipoCertificado.name).all()
    centros = Centro.query.filter_by(activo=True).order_by(Centro.name).all()

    # Año del filtro: ausente = año en curso, vacío = "Todos"; el form es GET,
    # así que al recargar debe respetar lo elegido.
    current_anio = anio_solicitado()

    return render_template('reportes/index.html',
        folios=[],
        tipos=tipos,
        anios=anios_con_folios(),
        centros=centros,
        current_anio=current_anio,
        # El form es GET: al recargar hay que respetar lo elegido en TODOS los
        # selects (antes solo el año; tipo/centro/estado se perdían en "Todos").
        current_tipo=request.args.get('tipoCert', type=int),
        current_centro=request.args.get('centroId', type=int),
        current_estado=request.args.get('estado') or None
    )


@reportes_bp.route('/api/data')
@login_required
def api_data():
    anio = anio_solicitado()
    tipo_id = request.args.get('tipoCert', type=int)
    centro_id = request.args.get('centroId', type=int)
    estado = request.args.get('estado')
    page = request.args.get('page', 1, type=int)
    per_page = min(max(request.args.get('per_page', 50, type=int), 1), 200)

    query = _build_query(anio, tipo_id, centro_id, estado)
    stats = _get_stats(anio, tipo_id, centro_id, estado)

    query = _add_eager_loading(query)
    pagination = query.order_by(Folio.folio, Folio.id).paginate(page=page, per_page=per_page, error_out=False)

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
            'fechaEntrega': f.entrega.fechaEntrega.strftime('%d/%m/%Y') if f.entrega and f.entrega.fechaEntrega else None,
            'entregado_por': f.entrega.usuario.username if f.entrega and f.entrega.usuario else None,
            'fechaDevolucion': f.devolucion.fechaDevolucion.strftime('%d/%m/%Y') if f.devolucion and f.devolucion.fechaDevolucion else None,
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
        entrega.fechaEntrega.strftime('%d/%m/%Y')
        if entrega and entrega.fechaEntrega else '-',
        entrega.usuario.username if entrega and entrega.usuario else '-',
        entrega.recibidoPor if entrega and entrega.recibidoPor else '-',
        devolucion.fechaDevolucion.strftime('%d/%m/%Y')
        if devolucion and devolucion.fechaDevolucion else '-',
        devolucion.usuario.username if devolucion and devolucion.usuario else '-',
        memo or '-',
    ]


@reportes_bp.route('/export/excel')
@login_required
def export_excel():
    anio = anio_solicitado()
    tipo_id = request.args.get('tipoCert', type=int)
    centro_id = request.args.get('centroId', type=int)
    estado = request.args.get('estado')
    return respuesta_excel(_build_query(anio, tipo_id, centro_id, estado), anio)


def respuesta_excel(query, anio, columnas=None, fila=None, nombre='folios', hoja='Folios',
                    opciones=()):
    """Excel de los folios de `query` (Reportes, listado de Folios, Datos de defunción).

    `columnas`/`fila` default COLUMNAS_REPORTE/fila_reporte; `opciones` son
    loaders extra para lo que lea `fila`.
    """
    columnas = columnas or COLUMNAS_REPORTE
    fila = fila or fila_reporte
    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment, PatternFill
    from openpyxl.utils import get_column_letter

    query = _add_eager_loading(query).options(*opciones)
    folios = _folios_por_lotes(query)

    # write_only: openpyxl no guarda el árbol de celdas en memoria (un
    # Workbook normal con 50k filas × 12 columnas pesa cientos de MB).
    wb = Workbook(write_only=True)
    ws = wb.create_sheet(f'{hoja} {anio or "Todos"}')

    headers = columnas
    # Ancho fijo: en write_only no se puede medir después de escribir.
    for i, header in enumerate(headers, 1):
        ws.column_dimensions[get_column_letter(i)].width = \
            max(len(header) + 4, ANCHO_MIN_COLUMNA)

    header_font = Font(bold=True, color='FFFFFF')
    header_fill = PatternFill(start_color='0D6EFD', end_color='0D6EFD', fill_type='solid')
    header_align = Alignment(horizontal='center')
    ws.append([celda_segura(ws, h, font=header_font, fill=header_fill,
                            alignment=header_align) for h in headers])

    for f in folios:
        ws.append([celda_segura(ws, valor) for valor in fila(f)])

    output = BytesIO()
    wb.save(output)
    output.seek(0)

    response = make_response(output.getvalue())
    response.headers['Content-Type'] = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    response.headers['Content-Disposition'] = f'attachment; filename={nombre}_{anio or "todos"}.xlsx'
    return response


@reportes_bp.route('/export/pdf')
@login_required
def export_pdf():
    anio = anio_solicitado()
    tipo_id = request.args.get('tipoCert', type=int)
    centro_id = request.args.get('centroId', type=int)
    estado = request.args.get('estado')
    return respuesta_pdf(_build_query(anio, tipo_id, centro_id, estado), anio,
                         url_for('reportes.index'))


def respuesta_pdf(query, anio, volver, columnas=None, fila=None, nombre='folios',
                  titulo='Reporte de Folios', opciones=()):
    """PDF de los folios de `query`; si excede el tope redirige a `volver`."""
    columnas = columnas or COLUMNAS_REPORTE
    fila = fila or fila_reporte
    from weasyprint import HTML

    # WeasyPrint arma todo el documento en memoria: decenas de miles de filas
    # superan el timeout de gunicorn (120 s) y la RAM del worker.
    maximo = current_app.config.get('REPORTE_PDF_MAX_FILAS', 5000)
    total = query.count()
    if total > maximo:
        flash(f'El reporte tiene {total} folios y el PDF admite hasta {maximo}. '
              'Aplique más filtros o descargue el Excel.', 'warning')
        return redirect(volver)
    query = _add_eager_loading(query).options(*opciones)
    folios = query.order_by(Folio.folio, Folio.id).all()

    encabezado = encabezado_pdf(f'{titulo} - Año {anio or "Todos"}')
    thead = ''.join(f'<th>{columna}</th>' for columna in columnas)
    html_content = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <style>
            @page {{ size: landscape; margin: 1.5cm; }}
            body {{ font-family: Arial, sans-serif; margin: 20px; font-size: 10px; }}
            h1 {{ color: #0d6efd; text-align: center; font-size: 16px; }}
            h2 {{ color: #333; text-align: center; font-size: 13px; margin-top: 5px; }}
            h3 {{ color: #666; text-align: center; font-size: 11px; margin-top: 5px; }}
            table {{ width: 100%; border-collapse: collapse; margin-top: 15px; font-size: 9px; }}
            th, td {{ border: 1px solid #ddd; padding: 5px 6px; text-align: left; }}
            th {{ background-color: #0d6efd; color: white; font-size: 9px; }}
            tr:nth-child(even) {{ background-color: #f2f2f2; }}
            .header {{ text-align: center; margin-bottom: 20px; }}
            .date {{ color: #666; font-size: 10px; text-align: right; margin-bottom: 10px; }}
        </style>
    </head>
    <body>
        {encabezado}
        <p class="date">Generado: {datetime.now().strftime('%d/%m/%Y %H:%M')}</p>
        <table>
            <thead>
                <tr>{thead}</tr>
            </thead>
            <tbody>
    """

    filas = []
    for f in folios:
        filas.append('<tr>' + ''.join(
            f'<td>{escape(str(valor))}</td>' for valor in fila(f))
            + '</tr>')

    html_content += ''.join(filas)
    html_content += """
            </tbody>
        </table>
    </body>
    </html>
    """

    pdf = HTML(string=html_content).write_pdf()

    response = make_response(pdf)
    response.headers['Content-Type'] = 'application/pdf'
    response.headers['Content-Disposition'] = f'attachment; filename={nombre}_{anio or "todos"}.pdf'
    return response
