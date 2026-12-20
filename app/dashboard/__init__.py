from flask import Blueprint, render_template, jsonify, request
from flask_login import login_required
from app.extensions import db
from sqlalchemy import func, or_
from sqlalchemy.orm import selectinload
from app.models.folio import ESTADOS_ENTREGABLES, Folio
from app.models.centro import Centro
from app.models.entrega_folio import EntregaFolio
from app.models.devolucion_folio import DevolucionFolio
from app.models.tipo_certificado import TipoCertificado
from app.services.kpis import conteos_folios
from app.services.queries import anio_solicitado, anios_con_folios
from datetime import date, datetime
from urllib.parse import urlencode

dashboard_bp = Blueprint('dashboard', __name__, url_prefix='/dashboard')


def _filtros():
    """(año, centro, tipo) del dashboard: año ausente = en curso, vacío = todos."""
    return (anio_solicitado(), request.args.get('centroId', type=int),
            request.args.get('tipoCert', type=int))


def _folios_filtrados(anio, centro_id, tipo_id=None):
    """Folios del año y, si se pide, solo los de ese tipo / entregados a ese centro
    (el centro, como en Reportes)."""
    query = Folio.query
    if anio:
        query = query.filter(Folio.anioCert == anio)
    if tipo_id:
        query = query.filter(Folio.tipoCert_id == tipo_id)
    if centro_id:
        query = query.join(EntregaFolio, Folio.entrega).filter(EntregaFolio.centroId == centro_id)
    return query


def _por_fecha_y_centro(query, modelo, columna, anio, centro_id, tipo_id=None,
                        folio_unido=False):
    """Movimientos (entregas/devoluciones) del año de su fecha, del centro y del
    tipo de certificado de su folio. `folio_unido`: la query ya hizo el join a Folio."""
    if anio:
        query = query.filter(columna >= date(anio, 1, 1), columna < date(anio + 1, 1, 1))
    if centro_id:
        query = query.filter(modelo.centroId == centro_id)
    if tipo_id:
        if not folio_unido:
            query = query.join(Folio, Folio.id == modelo.folio_id)
        query = query.filter(Folio.tipoCert_id == tipo_id)
    return query


@dashboard_bp.route('/')
@login_required
def index():
    year, centro_id, tipo_id = _filtros()

    kpis = conteos_folios(_folios_filtrados(year, centro_id, tipo_id))
    (total_folios, digitados, escaneados, nulos,
     disponibles, entregados, devueltos) = (
        kpis['total'], kpis['digitados'], kpis['escaneados'], kpis['nulos'],
        kpis['disponibles'], kpis['entregados'], kpis['devueltos'])

    # La plantilla recorre folio.folio y folio.entrega.centro por fila
    entregas_recientes = _por_fecha_y_centro(EntregaFolio.query.options(
        selectinload(EntregaFolio.folio).selectinload(Folio.entrega)
            .selectinload(EntregaFolio.centro),
        selectinload(EntregaFolio.folio).selectinload(Folio.tipo_cert),
        selectinload(EntregaFolio.centro),
        selectinload(EntregaFolio.usuario),
    ), EntregaFolio, EntregaFolio.fechaEntrega, year, centro_id, tipo_id) \
        .order_by(EntregaFolio.created_at.desc()).limit(5).all()

    devoluciones_recientes = _por_fecha_y_centro(DevolucionFolio.query.options(
        selectinload(DevolucionFolio.folio).selectinload(Folio.tipo_cert),
        selectinload(DevolucionFolio.centro),
        selectinload(DevolucionFolio.usuario),
    ), DevolucionFolio, DevolucionFolio.fechaDevolucion, year, centro_id, tipo_id) \
        .order_by(DevolucionFolio.created_at.desc()).limit(5).all()

    # Disponibles por tipo: todos los tipos activos (un 0 avisa de falta de stock)
    # y los inactivos que aún tengan disponibles, para que la suma cuadre.
    # Siguiente = el número más bajo (como lo ordena Nueva entrega), del año más
    # antiguo si se ven todos los años: los números se repiten entre años.
    disp, siguiente = {}, {}
    for tid, anio, minimo, n in (
            _folios_filtrados(year, centro_id, tipo_id)
            .filter(Folio.estado.in_(ESTADOS_ENTREGABLES), Folio.nulo == False)
            .with_entities(Folio.tipoCert_id, Folio.anioCert,
                           func.min(Folio.folio), func.count(Folio.id))
            .group_by(Folio.tipoCert_id, Folio.anioCert).all()):
        disp[tid] = disp.get(tid, 0) + n
        siguiente[tid] = min(siguiente.get(tid, (anio, minimo)), (anio, minimo))
    q_tipos = TipoCertificado.query.filter(
        or_(TipoCertificado.activo == True, TipoCertificado.id.in_(list(disp))))
    if tipo_id:
        q_tipos = q_tipos.filter(TipoCertificado.id == tipo_id)
    disponibles_tipo = [(t, disp.get(t.id, 0), siguiente.get(t.id))
                        for t in q_tipos.order_by(TipoCertificado.name).all()]

    centros = Centro.query.filter_by(activo=True).order_by(Centro.name).all()
    centro = db.session.get(Centro, centro_id) if centro_id else None
    tipos = TipoCertificado.query.filter_by(activo=True).order_by(TipoCertificado.name).all()
    tipo = db.session.get(TipoCertificado, tipo_id) if tipo_id else None
    extra = {**({'centroId': centro_id} if centro_id else {}),
             **({'tipoCert': tipo_id} if tipo_id else {})}

    return render_template('dashboard/index.html',
        total_folios=total_folios,
        digitados=digitados,
        escaneados=escaneados,
        nulos=nulos,
        disponibles=disponibles,
        disponibles_tipo=disponibles_tipo,
        reservados=kpis['reservados'],
        entregados=entregados,
        devueltos=devueltos,
        entregas_recientes=entregas_recientes,
        devoluciones_recientes=devoluciones_recientes,
        year=year,
        centros=centros,
        anios=anios_con_folios(),
        current_centro=centro_id,
        centro_nombre=centro.name if centro else None,
        tipos=tipos,
        current_tipo=tipo_id,
        tipo_nombre=tipo.name if tipo else None,
        # Los fetch del chart y del modal llevan el mismo filtro que la página.
        # La tendencia usa `anio` (su contrato propio: 400 si no es número).
        qs_tendencia=urlencode({'anio': year if year else '', **extra}),
        qs_desglose=urlencode({'anioCert': year if year else '', **extra}),
    )


MESES = ['Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun',
         'Jul', 'Ago', 'Sep', 'Oct', 'Nov', 'Dic']


def _movimientos_por_periodo(modelo, columna, unidad, anio, centro_id, tipo_id):
    """{tipo_id: {periodo: cantidad}} de entregas o devoluciones.

    `unidad` es 'month' (un año) o 'year' (todos los años).
    """
    periodo = func.extract(unidad, columna)
    # Rango de fechas (no extract(year)) para el año: así el filtro puede usar índice.
    query = _por_fecha_y_centro(
        db.session.query(periodo, Folio.tipoCert_id, func.count(modelo.id))
        .select_from(modelo).join(Folio, Folio.id == modelo.folio_id),
        modelo, columna, anio, centro_id, tipo_id, folio_unido=True)
    por_tipo = {}
    for p, tid, n in query.group_by(periodo, Folio.tipoCert_id).all():
        por_tipo.setdefault(tid, {})[int(p)] = int(n)
    return por_tipo


def _series(anio, centro_id, tipo_id):
    """Series del gráfico: por mes (un año) o por año (anio=None), por tipo y en total.

    Los totales salen de sumar las series por tipo: son la misma consulta, así
    el gráfico no puede discrepar de sí mismo. Solo aparecen los tipos con
    movimientos en el período.
    """
    unidad = 'month' if anio else 'year'
    ent = _movimientos_por_periodo(EntregaFolio, EntregaFolio.fechaEntrega,
                                   unidad, anio, centro_id, tipo_id)
    dev = _movimientos_por_periodo(DevolucionFolio, DevolucionFolio.fechaDevolucion,
                                   unidad, anio, centro_id, tipo_id)
    if anio:
        periodos, etiquetas = list(range(1, 13)), MESES
    else:
        periodos = sorted({p for d in (ent, dev) for serie in d.values() for p in serie})
        etiquetas = [str(p) for p in periodos]

    ids = set(ent) | set(dev)
    tipos = TipoCertificado.query.filter(TipoCertificado.id.in_(ids)).all() if ids else []
    por_tipo = [{
        'id': t.id, 'nombre': t.name, 'color': t.color or '#6c757d',
        'entregas': [ent.get(t.id, {}).get(p, 0) for p in periodos],
        'devoluciones': [dev.get(t.id, {}).get(p, 0) for p in periodos],
    } for t in sorted(tipos, key=lambda t: t.name)]

    def total(metrica):
        return [sum(t[metrica][i] for t in por_tipo) for i in range(len(periodos))]

    return dict(etiquetas=etiquetas, entregas=total('entregas'),
                devoluciones=total('devoluciones'), por_tipo=por_tipo)


@dashboard_bp.route('/api/tendencia')
@login_required
def tendencia():
    """Entregas y devoluciones del gráfico del dashboard, en total y por tipo.

    `anio` ausente = año en curso (serie mensual); `anio=` vacío = todos, y la
    serie pasa a ser un punto por año (12 meses de un solo año no tienen sentido
    sumando varios). `centroId` y `tipoCert` opcionales acotan las series.
    """
    raw = request.args.get('anio')
    centro_id = request.args.get('centroId', type=int)
    tipo_id = request.args.get('tipoCert', type=int)
    if raw is None:
        anio = datetime.now().year
    elif not raw.strip():
        anio = None
    else:
        try:
            anio = int(raw)
        except (TypeError, ValueError):
            return jsonify(error='El año solicitado no es válido.'), 400
    if anio is not None and (anio < 2000 or anio > datetime.now().year + 1):
        return jsonify(error='El año solicitado no es válido.'), 400

    return jsonify(anio=anio, agrupacion='mes' if anio else 'anio',
                   **_series(anio, centro_id, tipo_id))


@dashboard_bp.route('/api/disponibles_por_tipo')
@login_required
def disponibles_por_tipo():
    year = datetime.now().year
    result = db.session.query(
        TipoCertificado.name,
        TipoCertificado.color,
        func.count(Folio.id)
    ).join(Folio, Folio.tipoCert_id == TipoCertificado.id).filter(
        Folio.anioCert == year,
        Folio.estado == 'disponible',
        Folio.nulo == False
    ).group_by(TipoCertificado.name, TipoCertificado.color).all()

    tipos = [{'nombre': nombre, 'color': color or '#6c757d', 'cantidad': cantidad} for nombre, color, cantidad in result]
    return jsonify(tipos=tipos)


@dashboard_bp.route('/api/folios_por_tipo')
@login_required
def folios_por_tipo():
    year, centro_id, tipo_id = _filtros()
    filtro = request.args.get('filter', 'total')

    query = db.session.query(
        TipoCertificado.name,
        TipoCertificado.color,
        func.count(Folio.id)
    ).join(Folio, Folio.tipoCert_id == TipoCertificado.id)
    if year:
        query = query.filter(Folio.anioCert == year)
    if tipo_id:
        query = query.filter(Folio.tipoCert_id == tipo_id)
    if centro_id:
        query = query.join(EntregaFolio, EntregaFolio.folio_id == Folio.id) \
            .filter(EntregaFolio.centroId == centro_id)

    filtros = {
        'digitado': (Folio.digitado == True,),
        'escaneado': (Folio.escaneado == True,),
        'nulo': (Folio.nulo == True,),
        'disponible': (Folio.estado.in_(ESTADOS_ENTREGABLES), Folio.nulo == False),
        'reservado': (Folio.estado == 'reservado', Folio.nulo == False),
        'entregado': (Folio.estado == 'entregado', Folio.nulo == False),
        'devuelto': (Folio.estado == 'devuelto', Folio.nulo == False),
    }
    if filtro != 'total':
        if filtro not in filtros:
            return jsonify(error='El filtro solicitado no es válido.'), 400
        query = query.filter(*filtros[filtro])

    result = query.group_by(TipoCertificado.name, TipoCertificado.color).all()

    tipos = [{'nombre': nombre, 'color': color or '#6c757d', 'cantidad': cantidad} for nombre, color, cantidad in result]
    return jsonify(tipos=tipos)
