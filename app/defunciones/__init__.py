"""Datos de defunción: edad y pregunta 14 de folios de tipos habilitados.

Captura rápida (folio → Enter → edad/P14 → guardar y siguiente), importación
Excel y listado exportable. Toda escritura pasa por
`app/services/defunciones.py::guardar` (bloquea folios nulos y tipos sin
`captura_defuncion`).
"""

from datetime import date

from flask import (Blueprint, flash, jsonify, redirect, render_template, request,
                   session, url_for)
from flask_login import current_user, login_required

from app.decorators import permiso_requerido
from app.extensions import db
from app.models.folio import Folio
from app.models.tipo_certificado import TipoCertificado
from app.services.defunciones import (CapturaError, guardar as guardar_datos,
                                      parsear_edad, parsear_p14, validar_folio)
from app.services.emparejar_folios import ERROR_AMBIGUO
from app.services.queries import anios_con_folios
from app.utils import quiere_json

defunciones_bp = Blueprint('defunciones', __name__, url_prefix='/defunciones')

MAX_RECIENTES = 10
_SESION_RECIENTES = 'defunciones_recientes'


def tipos_con_captura():
    return TipoCertificado.query.filter_by(captura_defuncion=True) \
        .order_by(TipoCertificado.name).all()


def _buscar_folio(numero, anio, tipo_id):
    """(folio, None, 200) o (None, error, status) para la captura rápida.

    Sin tipo, busca solo entre tipos con captura: un "1000" de Nacimientos no
    vuelve ambiguo el 1000 de Defunciones.
    """
    if numero is None or numero <= 0:
        return None, 'Número inválido', 400
    query = Folio.query.filter(Folio.folio == numero)
    if anio:
        query = query.filter(Folio.anioCert == anio)
    if tipo_id:
        query = query.filter(Folio.tipoCert_id == tipo_id)
    else:
        query = query.join(TipoCertificado).filter(TipoCertificado.captura_defuncion.is_(True))
    folios = query.limit(2).all()
    if not folios:
        return None, 'No existe', 404
    if len(folios) > 1:
        return None, ERROR_AMBIGUO, 409
    folio = folios[0]
    if not folio.tipo_cert.captura_defuncion:
        try:
            validar_folio(folio)
        except CapturaError as e:
            return None, str(e), 422
    return folio, None, 200


def _folio_json(folio):
    dato = folio.defuncion
    data = {
        'id': folio.id,
        'folio': folio.folio,
        'anio': folio.anioCert,
        'tipo': folio.tipo_cert.name,
        'centro': folio.entrega.centro.name if folio.entrega and folio.entrega.centro else None,
        'estado': folio.estado,
        'nulo': bool(folio.nulo),
        'edad': dato.edad if dato else None,
        'pregunta14': dato.pregunta14 if dato else None,
        'url': url_for('folios.details', id=folio.id),
    }
    try:
        validar_folio(folio)
    except CapturaError as e:
        data['bloqueado'] = str(e)
    return data


def _recordar(folio_id):
    recientes = [i for i in session.get(_SESION_RECIENTES, []) if i != folio_id]
    session[_SESION_RECIENTES] = [folio_id] + recientes[:MAX_RECIENTES - 1]


@defunciones_bp.route('/')
@login_required
def index():
    return render_template('defunciones/index.html')


@defunciones_bp.route('/capturar')
@permiso_requerido('defunciones.capturar', hacia='blueprint')
def capturar():
    tipos = tipos_con_captura()
    anio = request.args.get('anio', type=int) or date.today().year
    tipo_id = request.args.get('tipo', type=int)
    if tipo_id is None and len(tipos) == 1:
        tipo_id = tipos[0].id
    ids = session.get(_SESION_RECIENTES, [])
    por_id = {f.id: f for f in Folio.query.filter(Folio.id.in_(ids)).all()} if ids else {}
    recientes = [por_id[i] for i in ids if i in por_id]
    return render_template('defunciones/capturar.html', tipos=tipos, anios=anios_con_folios(),
                           current_anio=anio, current_tipo=tipo_id, recientes=recientes)


@defunciones_bp.route('/api/folio')
@permiso_requerido('defunciones.capturar', hacia='blueprint')
def api_folio():
    folio, error, status = _buscar_folio(
        request.args.get('numero', type=int), request.args.get('anio', type=int),
        request.args.get('tipo', type=int))
    if error:
        return jsonify({'error': error}), status
    return jsonify(_folio_json(folio))


@defunciones_bp.route('/guardar', methods=['POST'])
@permiso_requerido('defunciones.capturar', hacia='blueprint')
def guardar():
    como_json = quiere_json()
    volver = url_for('defunciones.capturar',
                     **{k: request.form[k] for k in ('anio', 'tipo') if request.form.get(k)})

    def _fallo(mensaje):
        db.session.rollback()
        if como_json:
            return jsonify({'error': mensaje}), 400
        flash(mensaje, 'danger')
        return redirect(volver)

    folio = db.session.get(Folio, request.form.get('folio_id', type=int) or 0)
    if folio is None:
        return _fallo('Folio no encontrado.')
    try:
        edad = parsear_edad(request.form.get('edad', ''))
        p14 = parsear_p14(request.form.get('pregunta14', ''))
        accion = guardar_datos(folio, edad, p14, current_user.id)
    except ValueError as e:  # incluye CapturaError
        return _fallo(str(e))
    db.session.commit()
    _recordar(folio.id)
    if como_json:
        return jsonify({'ok': True, 'accion': accion, 'folio': folio.folio})
    flash(f'Folio {folio.folio}: datos guardados.', 'success')
    return redirect(volver)
