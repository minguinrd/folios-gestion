"""Regla de entrega única de los memorándums (desde ANIO_CON_MEMO).

Vive aparte de services/memos.py para que movimientos la use sin importar
memos (memos sí importa movimientos: `entregar` crea la entrega).
"""

from sqlalchemy import and_

from app.models.folio import ESTADOS_ENTREGABLES, Folio
from app.models.memo import ANIO_CON_MEMO


def motivo_no_entregable(folio, centro_id, memo=None):
    """None si `folio` puede entregarse a `centro_id`; si no, el motivo.

    Reservado → solo entregando SU memo (`memo`; vigente, mismo centro): la
    entrega de un memo se registra desde el memo, nunca desde Nueva entrega.
    Disponible / devuelto vacío → solo sin memo y si es de un año anterior a
    ANIO_CON_MEMO. Nulo, nunca.
    """
    if folio.nulo:
        return 'El folio está marcado como nulo.'
    if folio.estado == 'reservado':
        propio = folio.memo
        if propio is None or propio.anulado:
            return 'El folio está reservado sin un memo vigente.'
        if memo is None or memo.id != propio.id:
            return f'Reservado en el memo {propio.numero}: se entrega desde ese memo.'
        if propio.centroId != centro_id:
            return f'Reservado en el memo {propio.numero} para {propio.centro.name}.'
        return None
    if memo is not None:
        return 'El folio no está reservado en este memo.'

    if folio.estado not in ESTADOS_ENTREGABLES:
        return 'El folio no está disponible.'
    if folio.anioCert >= ANIO_CON_MEMO:
        return (f'Folio de {folio.anioCert}: debe estar reservado en un memorándum '
                'para entregarse.')
    return None


def filtro_entregables():
    """Lo que se entrega SIN memo (Nueva entrega, editar una entrega sin memo):
    misma regla que motivo_no_entregable(memo=None), como condición SQL."""
    return and_(Folio.nulo.is_(False), Folio.estado.in_(ESTADOS_ENTREGABLES),
                Folio.anioCert < ANIO_CON_MEMO)


def estado_al_revertir_entrega(folio, hubo_devolucion_vacia):
    """Al anular/quitar una entrega: con memo vigente vuelve a reservado."""
    if folio.memo is not None and not folio.memo.anulado:
        return 'reservado'
    return 'devuelto_vacio' if hubo_devolucion_vacia else 'disponible'
