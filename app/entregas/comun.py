"""Lo que comparten las rutas de entregas (__init__.py) y de memos (memos.py):
el blueprint y la salida tras registrar. Aparte para que memos.py no importe
__init__.py (que importa memos.py al final para registrar sus rutas)."""

from flask import Blueprint, flash, redirect, url_for

from app.models.entrega_folio import EntregaFolio
from app.services import movimientos as mov

entregas_bp = Blueprint('entregas', __name__, url_prefix='/entregas')


def _tras_registrar(count, omitidos, entrega):
    """Aviso del registro y, si se creó la entrega, a su detalle: allí está su
    conduce (el aviso lo ofrece). Sin entrega, al listado."""
    mensaje, categoria = mov.aviso_registro(EntregaFolio, int(count > 0), count, omitidos)
    if entrega is None:
        flash(mensaje, categoria)
        return redirect(url_for('entregas.index'))
    flash(f'{mensaje} Imprima el conduce de entrega con el botón «Conduce de entrega».', categoria)
    return redirect(url_for('entregas.detalle', id=entrega.id))
