"""Inspecciones: detecta errores humanos ya registrados en los datos.

Solo lectura: cada chequeo lista hallazgos con un link a la pantalla de
edición del módulo dueño (URLS_CORREGIR). La corrección ocurre allí.
"""

from flask import Blueprint, abort, render_template, request, url_for
from flask_login import login_required

from app.decorators import permiso_requerido
from app.extensions import db
from app.models.devolucion_folio import DevolucionFolio
from app.models.entrega_folio import EntregaFolio
from app.services.inspecciones import (CHEQUEOS, URLS_CORREGIR,
                                       PERMISOS_EDITAR)

inspecciones_bp = Blueprint('inspecciones', __name__, url_prefix='/inspecciones')


def _url_corregir(modulo, registro_id):
    """Entregas/devoluciones se corrigen en su encabezado (afecta a todos sus
    folios); los chequeos dan el id del registro por folio. Sin encabezado
    (no debería quedar ninguno tras 0021) → detalle del folio."""
    modelo = {'entregas': EntregaFolio, 'devoluciones': DevolucionFolio}.get(modulo)
    if modelo is None:
        return url_for(URLS_CORREGIR[modulo], id=registro_id)
    registro = db.session.get(modelo, registro_id)
    encabezado = registro.entregaId if modelo is EntregaFolio else registro.devolucionId
    if encabezado is None:
        return url_for('folios.details', id=registro.folio_id)
    return url_for(URLS_CORREGIR[modulo], id=encabezado)


@inspecciones_bp.route('/')
@login_required
@permiso_requerido('inspecciones.ver')
def index():
    conteos = {clave: c['query']().count() for clave, c in CHEQUEOS.items()}
    return render_template('inspecciones/index.html', chequeos=CHEQUEOS,
                           conteos=conteos)


@inspecciones_bp.route('/<clave>')
@login_required
@permiso_requerido('inspecciones.ver')
def detalle(clave):
    chequeo = CHEQUEOS.get(clave)
    if chequeo is None:
        abort(404)
    pag = chequeo['query']().paginate(
        page=request.args.get('page', 1, type=int), per_page=25,
        error_out=False)
    hallazgos = []
    for row in pag.items:
        h = chequeo['formatear'](row)
        h['url'] = _url_corregir(h['modulo'], h['registro_id'])
        # El panel de estado apunta al endpoint JSON de cambio de estado;
        # el link plano (sin permiso de edición) sigue a details, donde
        # vive el form de estado condicional.
        h['url_panel'] = (
            url_for('folios.cambiar_estado', id=h['registro_id'])
            if h['modulo'] == 'folios' else h['url'])
        # Chequeos con registro cruzado (devolucion-antes-entrega): control
        # propio para la entrega, gateado por su permiso en el template.
        if h.get('entrega_id'):
            h['url_entrega'] = _url_corregir('entregas', h['entrega_id'])
        hallazgos.append(h)
    return render_template('inspecciones/detalle.html', clave=clave,
                           chequeo=chequeo, hallazgos=hallazgos,
                           pagination=pag, PERMISOS_EDITAR=PERMISOS_EDITAR)
