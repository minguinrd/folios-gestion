"""Consultas con ORM moderno (Query.get() es legacy y emite LegacyAPIWarning)."""

from datetime import date

from flask import abort, request, url_for

from app.extensions import db


def get_or_404(Model, ident, description=None):
    """db.session.get + 404 — equivalente a Model.query.get_or_404 sin warnings."""
    obj = db.session.get(Model, ident)
    if obj is None:
        abort(404, description=description)
    return obj


def usuario_activo(raw, fallback):
    """Valor crudo de un form (usuarioId) → Usuario activo; si falta o no
    califica, devuelve `fallback` para que la operación nunca se rompa."""
    from app.models.usuario import Usuario
    try:
        uid = int(raw)
    except (TypeError, ValueError):
        return fallback
    usuario = db.session.get(Usuario, uid)
    if usuario is None or not usuario.activo:
        return fallback
    return usuario


def mapas_importacion():
    """({nombre de tipo activo en minúsculas: id}, {nombre exacto de centro: Centro})
    para resolver las celdas de un .xlsx importado."""
    from app.models.centro import Centro
    from app.models.tipo_certificado import TipoCertificado
    tipos = {t.name.strip().lower(): t.id
             for t in TipoCertificado.query.filter_by(activo=True).all()}
    return tipos, {c.name: c for c in Centro.query.all()}


def resolver_usuario_nombre(nombre):
    """Username de una celda Excel → (usuario, error).

    Obligatorio por fila: vacío → (None, 'Usuario vacío.'). Con valor se
    busca por username sin distinguir mayúsculas; si no existe o está
    inactivo → (None, 'Usuario desconocido: X.' / 'Usuario inactivo: X.')
    para que la vista previa marque la fila inválida.
    """
    from sqlalchemy import func

    from app.models.usuario import Usuario
    texto = str(nombre or '').strip()
    if not texto:
        return None, 'Usuario vacío.'
    usuario = Usuario.query.filter(
        func.lower(Usuario.username) == texto.lower()
    ).first()
    if usuario is None:
        return None, f'Usuario desconocido: {texto}.'
    if not usuario.activo:
        return None, f'Usuario inactivo: {texto}.'
    return usuario, None


def anios_con_folios():
    """Años para los filtros: los que tienen folios más el año en curso, desc.

    Antes los filtros generaban un rango fijo alrededor del año actual: los
    años viejos con datos no se podían elegir y aparecían años futuros vacíos.
    El año en curso se incluye siempre (en enero aún no tiene folios).
    """
    from app.models.folio import Folio
    anios = {a for (a,) in db.session.query(Folio.anioCert).distinct().all()}
    anios.add(date.today().year)
    return sorted(anios, reverse=True)


def filtrar_folios(query, anio=None, tipo_id=None, centro_id=None, estado=None):
    """Filtros de folios comunes a Folios, Reportes y Dashboard (None = sin filtrar).

    `centro_id`: folios entregados a ese centro. Un estado distinto de 'nulo'
    excluye los nulos, y «disponible» incluye los devueltos vacíos, como los KPIs.
    """
    from app.models.entrega_folio import EntregaFolio
    from app.models.folio import ESTADOS_ENTREGABLES, Folio
    if anio:
        query = query.filter(Folio.anioCert == anio)
    if tipo_id:
        query = query.filter(Folio.tipoCert_id == tipo_id)
    if centro_id:
        query = query.join(EntregaFolio, Folio.entrega).filter(EntregaFolio.centroId == centro_id)
    if estado == 'nulo':
        query = query.filter(Folio.nulo.is_(True))
    elif estado:
        query = query.filter(
            Folio.estado.in_(ESTADOS_ENTREGABLES if estado == 'disponible' else (estado,)),
            Folio.nulo.is_(False))
    return query


def con_relaciones(query):
    """Carga anticipada de lo que leen `fila_reporte` y la hoja de Google por folio."""
    from sqlalchemy.orm import selectinload

    from app.models.devolucion_folio import DevolucionFolio
    from app.models.entrega_folio import EntregaFolio
    from app.models.folio import Folio
    from app.models.memo import Memo
    return query.options(
        selectinload(Folio.tipo_cert),
        selectinload(Folio.entrega).selectinload(EntregaFolio.centro),
        selectinload(Folio.entrega).selectinload(EntregaFolio.usuario),
        selectinload(Folio.devolucion).selectinload(DevolucionFolio.centro),
        selectinload(Folio.devolucion).selectinload(DevolucionFolio.usuario),
        selectinload(Folio.memo).selectinload(Memo.centro),
    )


def url_con_filtros(endpoint):
    """URL de `endpoint` con los filtros GET actuales. `anioCert` vacío se conserva:
    significa «Todos», no es lo mismo que ausente."""
    return url_for(endpoint, **{k: v for k, v in request.args.items() if v or k == 'anioCert'})


def anio_solicitado(clave='anioCert'):
    """Año que filtra un listado: ausente = año en curso, vacío = todos.

    El select de año envía `anioCert=` (vacío) con «Todos», así que ausente y
    vacío se distinguen y los enlaces viejos con `anioCert=` siguen trayendo
    todos los años. Devuelve None cuando no hay que filtrar por año.

    El año en curso rige siempre que no se elija otro, aunque la pantalla tenga
    otros filtros (búsqueda por número, rango de fechas).
    """
    crudo = request.args.get(clave)
    sin_filtro = date.today().year
    if crudo is None:
        return sin_filtro
    crudo = crudo.strip()
    if not crudo:
        return None
    try:
        return int(crudo)
    except ValueError:
        return sin_filtro


def numero_contiene(columna, texto):
    """Filtro «el número contiene `texto`» sobre una columna Integer.

    CAST a texto (LIKE directo sobre Integer está deprecado en SQLAlchemy) y con
    `%`/`_` escapados: sin eso, buscar «%» o «_» listaba todos los folios.
    """
    from sqlalchemy import String, cast
    escapado = texto.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
    return cast(columna, String).like(f'%{escapado}%', escape='\\')
