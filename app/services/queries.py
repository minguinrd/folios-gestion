"""Consultas con ORM moderno (Query.get() es legacy y emite LegacyAPIWarning)."""

from datetime import date

from flask import abort, request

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


def anio_solicitado(clave='anioCert', omitir_defecto=False):
    """Año que filtra un listado: ausente = año en curso, vacío = todos.

    El select de año envía `anioCert=` (vacío) con «Todos», así que ausente y
    vacío se distinguen y los enlaces viejos con `anioCert=` siguen trayendo
    todos los años. Devuelve None cuando no hay que filtrar por año.

    `omitir_defecto`: la pantalla ya tiene otro filtro que acota (búsqueda por
    número, rango de fechas). Sin año explícito no se filtra: buscar un folio
    del año pasado en enero no debe parecer que no existe.
    """
    crudo = request.args.get(clave)
    sin_filtro = None if omitir_defecto else date.today().year
    if crudo is None:
        return sin_filtro
    crudo = crudo.strip()
    if not crudo:
        return None
    try:
        return int(crudo)
    except ValueError:
        return sin_filtro
