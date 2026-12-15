"""Datos de defunción (BIRMM): edad, pregunta 14 y pregunta 22 de folios de tipos habilitados.

Captura rápida (folio → Enter → edad/P14 → guardar y siguiente), importación
Excel, listado exportable y edición/eliminación por admin. Toda escritura pasa por
`app/services/defunciones.py::guardar` (bloquea folios nulos y tipos sin
`captura_defuncion`).
"""

import json
from datetime import date

from flask import (Blueprint, flash, jsonify, redirect, render_template, request,
                   session, url_for)
from flask_login import current_user, login_required

from app.decorators import admin_required, permiso_requerido
from app.defunciones.forms import ImportarDefuncionForm
from app.extensions import db, login_manager
from sqlalchemy.orm import selectinload

from app.models.centro import Centro
from app.models.defuncion_dato import (EDAD_CAPTURA_MAX, EDAD_CAPTURA_MIN, P14_OPCIONES,
                                        P22_OPCIONES, DefuncionDato)
from app.models.entrega_folio import EntregaFolio
from app.models.folio import Folio
from app.models.tipo_certificado import TipoCertificado
from app.services import import_excel
from app.services.defunciones import (CapturaError, capturado_por_otro, eliminar as eliminar_datos,
                                      estado_cambio, guardar as guardar_datos, parsear_edad,
                                      parsear_p14, parsear_p22, validar_autoria, validar_folio)
from app.services.queries import get_or_404
from app.services.emparejar_folios import ERROR_AMBIGUO, resolver_filas
from app.services.permisos import puede
from app.services.queries import anio_solicitado, anios_con_folios
from app.reportes import respuesta_excel, respuesta_pdf
from app.utils import a_hora_local, plural, quiere_json

defunciones_bp = Blueprint('defunciones', __name__, url_prefix='/defunciones')



def tiene_acceso(user=None):
    """Admin o usuario con grant de capturar/importar (el default de ambos es admin)."""
    return puede('defunciones.capturar', user) or puede('defunciones.importar', user)


def solo_propios():
    """Quien no es admin trabaja únicamente con los folios que él capturó."""
    return not current_user.is_admin()


@defunciones_bp.before_request
def _exigir_acceso():
    """Un solo gate para todo el módulo (listado, exports, captura, importación)."""
    if not current_user.is_authenticated:
        return login_manager.unauthorized()
    if not tiene_acceso():
        flash('No tiene permisos para acceder a esta sección.', 'danger')
        return redirect(url_for('dashboard.index'))


MAX_RECIENTES = 10
# Reglas que muestran las pantallas de captura e importación.
_REGLAS_CAPTURA = {'p14_opciones': P14_OPCIONES, 'p22_opciones': P22_OPCIONES, 'edad_min': EDAD_CAPTURA_MIN,
                   'edad_max': EDAD_CAPTURA_MAX}
HEADERS_DEFUNCION = ['folio', 'edad', 'pregunta14', 'pregunta22']
HEADERS_DEFUNCION_OPCIONALES = ['anio', 'tipo']
MAX_PREVIA_MOSTRAR = 200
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
    ajeno = solo_propios() and capturado_por_otro(folio, current_user.id)
    if ajeno:
        dato = None  # ni edad ni preguntas de lo que capturó otro usuario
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
        'pregunta22': dato.pregunta22 if dato else None,
        'url': url_for('folios.details', id=folio.id),
    }
    try:
        validar_folio(folio)
        if solo_propios():
            validar_autoria(folio, current_user.id)
    except CapturaError as e:
        data['bloqueado'] = str(e)
    return data


def _recordar(folio_id):
    recientes = [i for i in session.get(_SESION_RECIENTES, []) if i != folio_id]
    session[_SESION_RECIENTES] = [folio_id] + recientes[:MAX_RECIENTES - 1]


COLUMNAS_DEFUNCION = ['Folio', 'Año', 'Tipo', 'Centro', 'Edad',
                      'Pregunta 14', 'Pregunta 22', 'Capturado por', 'Actualizado']
_CARGA_DEFUNCION = (selectinload(Folio.defuncion).selectinload(DefuncionDato.usuario),)


def _opcion_p14(valor):
    """Filtro GET pregunta14 (código 1–7) → int o None."""
    try:
        return parsear_p14(valor) if valor else None
    except ValueError:
        return None


def fila_defuncion(f):
    """Valores en orden COLUMNAS_DEFUNCION; idénticos en Excel y PDF.

    El listado solo trae folios capturados (`_filtrar_defunciones`): `f.defuncion`
    siempre existe y tiene edad."""
    d = f.defuncion
    actualizado = a_hora_local(d.updateAt) if d.updateAt else None
    return [
        f.folio,
        f.anioCert,
        f.tipo_cert.name if f.tipo_cert else '',
        f.entrega.centro.name if f.entrega and f.entrega.centro else '',
        d.edad,
        d.pregunta14_texto or '',
        d.pregunta22_texto or '',
        d.usuario.username if d.usuario else '',
        actualizado.strftime('%d/%m/%Y %H:%M') if actualizado else '',
    ]


def _filtrar_defunciones(query):
    """Folios capturados (con edad) + filtros GET del listado (y sus exports).

    Los pendientes no salen nunca: se capturan desde /capturar o /importar."""
    busqueda = request.args.get('busqueda', '').strip()
    filtros = {
        # Sin año explícito rige el año en curso, también al buscar por número.
        'anio': anio_solicitado(),
        'tipo': request.args.get('tipoCert', type=int),
        'centro': request.args.get('centroId', type=int),
        'p14': _opcion_p14(request.args.get('pregunta14')),
        'busqueda': busqueda,
        'propios': solo_propios(),
    }
    # Solo lo capturado, también de tipos a los que luego se les apagó la
    # captura: apagar la bandera no debe esconder datos existentes.
    query = query.join(DefuncionDato, DefuncionDato.folio_id == Folio.id) \
        .filter(DefuncionDato.edad.isnot(None))
    if filtros['propios']:
        query = query.filter(DefuncionDato.user_id == current_user.id)
    if filtros['anio']:
        query = query.filter(Folio.anioCert == filtros['anio'])
    if filtros['tipo']:
        query = query.filter(Folio.tipoCert_id == filtros['tipo'])
    if filtros['centro']:
        query = query.join(EntregaFolio, EntregaFolio.folio_id == Folio.id) \
            .filter(EntregaFolio.centroId == filtros['centro'])
    if filtros['p14'] is not None:
        query = query.filter(DefuncionDato.pregunta14 == filtros['p14'])
    if filtros['busqueda'].isdigit():
        query = query.filter(Folio.folio == int(filtros['busqueda']))
    return query, filtros


@defunciones_bp.route('/')
@login_required
def index():
    query, filtros = _filtrar_defunciones(Folio.query.options(
        selectinload(Folio.tipo_cert), *_CARGA_DEFUNCION,
        selectinload(Folio.entrega).selectinload(EntregaFolio.centro)))
    page = request.args.get('page', 1, type=int)
    per_page = min(max(request.args.get('per_page', 25, type=int), 1), 200)
    pagination = query.order_by(Folio.folio, Folio.id) \
        .paginate(page=page, per_page=per_page, error_out=False)
    return render_template(
        'defunciones/index.html', pagination=pagination, folios=pagination.items,
        tipos=tipos_con_captura(), anios=anios_con_folios(),
        centros=Centro.query.order_by(Centro.name).all(), filtros=filtros,
        p14_opciones=P14_OPCIONES)


def _volver_listado():
    return url_for('defunciones.index', **{k: v for k, v in request.args.items()
                                  # anioCert vacío = «Todos»: no es lo mismo que ausente.
                                  if v or k == 'anioCert'})


@defunciones_bp.route('/export/excel')
@login_required
def export_excel():
    query, filtros = _filtrar_defunciones(Folio.query)
    return respuesta_excel(query, filtros['anio'], COLUMNAS_DEFUNCION, fila_defuncion,
                           nombre='birmm', hoja='BIRMM',
                           opciones=_CARGA_DEFUNCION)


@defunciones_bp.route('/export/pdf')
@login_required
def export_pdf():
    query, filtros = _filtrar_defunciones(Folio.query)
    return respuesta_pdf(query, filtros['anio'], _volver_listado(), COLUMNAS_DEFUNCION,
                         fila_defuncion, nombre='birmm',
                         titulo='BIRMM', opciones=_CARGA_DEFUNCION)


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
                           current_anio=anio, current_tipo=tipo_id, recientes=recientes,
                           **_REGLAS_CAPTURA)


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
        p22 = parsear_p22(request.form.get('pregunta22', ''))
        accion = guardar_datos(folio, edad, p14, p22, current_user.id,
                               solo_propios=solo_propios())
    except ValueError as e:  # incluye CapturaError
        return _fallo(str(e))
    db.session.commit()
    _recordar(folio.id)
    if como_json:
        return jsonify({'ok': True, 'accion': accion, 'folio': folio.folio})
    flash(f'Folio {folio.folio}: datos guardados.', 'success')
    return redirect(volver)


# ------------------------------------------- edición y eliminación (admin)


def _folio_capturado(folio_id):
    folio = get_or_404(Folio, folio_id)
    if folio.defuncion is None or folio.defuncion.edad is None:
        flash('El folio no tiene datos BIRMM capturados.', 'warning')
        return None
    return folio


@defunciones_bp.route('/<int:folio_id>/editar', methods=['GET', 'POST'])
@admin_required
def editar(folio_id):
    folio = _folio_capturado(folio_id)
    if folio is None:
        return redirect(_volver_listado())
    dato = folio.defuncion
    valores = {'edad': dato.edad, 'pregunta14': dato.pregunta14, 'pregunta22': dato.pregunta22}
    if request.method == 'POST':
        valores = {k: request.form.get(k, '') for k in valores}
        try:
            accion = guardar_datos(folio, parsear_edad(valores['edad']),
                                   parsear_p14(valores['pregunta14']),
                                   parsear_p22(valores['pregunta22']), current_user.id)
        except ValueError as e:  # incluye CapturaError (folio nulo o tipo sin captura)
            db.session.rollback()
            flash(str(e), 'danger')
        else:
            db.session.commit()
            flash(f'Folio {folio.folio}: datos actualizados.' if accion != 'SIN_CAMBIOS'
                  else f'Folio {folio.folio}: sin cambios.', 'success')
            return redirect(_volver_listado())
    return render_template('defunciones/editar.html', folio=folio, valores=valores,
                           volver=_volver_listado(), **_REGLAS_CAPTURA)


@defunciones_bp.route('/<int:folio_id>/eliminar', methods=['POST'])
@admin_required
def eliminar(folio_id):
    folio = _folio_capturado(folio_id)
    if folio is not None:
        eliminar_datos(folio, current_user.id)
        db.session.commit()
        flash(f'Folio {folio.folio}: datos BIRMM eliminados.', 'success')
    return redirect(_volver_listado())


# ------------------------------------------------------------- importación


def _preview_importacion(filas):
    """Filas del Excel → (preview, payload). Payload solo Nuevo/Sobrescribe."""
    preview, payload = [], []
    solo = {t.id for t in tipos_con_captura()}
    for r in resolver_filas(filas, solo_tipos=solo):
        fila = r['fila']
        item = {'n': r['n'], 'folio': r['folio'], 'anio': r['anio'], 'tipo': r['tipo'],
                'edad': fila.get('edad'), 'pregunta14': fila.get('pregunta14'),
                'pregunta22': fila.get('pregunta22'), 'resultado': None, 'error': r['error']}
        preview.append(item)
        folio = r['obj']
        if folio is None:
            continue
        try:
            edad = parsear_edad(fila.get('edad'))
            p14 = parsear_p14(fila.get('pregunta14'))
            p22 = parsear_p22(fila.get('pregunta22'))
        except ValueError as e:
            item['error'] = str(e)
            continue
        if not folio.tipo_cert.captura_defuncion:
            item['error'] = 'Tipo sin captura'
            continue
        if folio.nulo:
            item['error'] = 'Folio nulo'
            continue
        if solo_propios() and capturado_por_otro(folio, current_user.id):
            item['error'] = 'Capturado por otro usuario'
            continue
        item['edad'], item['pregunta14'] = edad, P14_OPCIONES[p14]
        item['pregunta22'] = P22_OPCIONES[p22]
        item['resultado'] = estado_cambio(folio, edad, p14, p22)
        if item['resultado'] != 'Sin cambios':
            payload.append({'id': folio.id, 'edad': edad, 'p14': p14, 'p22': p22})
    return preview, payload


def _parsear_payload(raw):
    """Hidden payload → lista de (id, edad, p14, p22) validada, o None si es inválido.

    El hidden es editable: se revalida todo (forma, tipos estrictos, rangos,
    ids únicos). Lo que dependa de la DB (nulo, tipo) lo decide `guardar`.
    """
    try:
        datos = json.loads(raw or '')
    except (TypeError, ValueError):
        return None
    if not isinstance(datos, list) or not datos \
            or len(datos) > import_excel.MAX_FOLIOS_POR_ARCHIVO:
        return None
    items, ids = [], set()
    for d in datos:
        if not isinstance(d, dict) or set(d) != {'id', 'edad', 'p14', 'p22'}:
            return None
        fid, edad, p14, p22 = d['id'], d['edad'], d['p14'], d['p22']
        if not isinstance(fid, int) or isinstance(fid, bool) or fid <= 0 or fid in ids:
            return None
        if isinstance(p14, bool) or p14 not in P14_OPCIONES \
                or isinstance(p22, bool) or p22 not in P22_OPCIONES \
                or not isinstance(edad, int) or isinstance(edad, bool):
            return None
        try:
            parsear_edad(edad)
        except ValueError:
            return None
        ids.add(fid)
        items.append((fid, edad, p14, p22))
    return items


@defunciones_bp.route('/plantilla')
@permiso_requerido('defunciones.importar', hacia='blueprint')
def plantilla():
    tipos = tipos_con_captura()
    return import_excel.respuesta_plantilla(
        'plantilla_defunciones.xlsx', HEADERS_DEFUNCION + HEADERS_DEFUNCION_OPCIONALES,
        [1000, 45, 5, 6, date.today().year, tipos[0].name if tipos else ''])


@defunciones_bp.route('/importar', methods=['GET', 'POST'])
@permiso_requerido('defunciones.importar', hacia='blueprint')
def importar():
    form = ImportarDefuncionForm()
    if form.validate_on_submit():
        try:
            filas = import_excel.leer_filas(
                form.archivo.data, HEADERS_DEFUNCION, import_excel.MAX_FOLIOS_POR_ARCHIVO,
                opcionales=HEADERS_DEFUNCION_OPCIONALES)
        except import_excel.ImportExcelError as e:
            flash(str(e), 'danger')
            return render_template('defunciones/importar.html', form=form, **_REGLAS_CAPTURA)
        preview, payload = _preview_importacion(filas)
        if not payload:
            flash('Ninguna fila del archivo tiene datos nuevos que guardar.', 'warning')
        return render_template(
            'defunciones/importar.html', form=form, preview=preview,
            payload_json=json.dumps(payload) if payload else None,
            total_validas=len(payload), max_mostrar=MAX_PREVIA_MOSTRAR,
            **_REGLAS_CAPTURA)
    return render_template('defunciones/importar.html', form=form, **_REGLAS_CAPTURA)


@defunciones_bp.route('/importar/confirmar', methods=['POST'])
@permiso_requerido('defunciones.importar', hacia='blueprint')
def importar_confirmar():
    items = _parsear_payload(request.form.get('payload'))
    if items is None:
        flash('Datos de importación inválidos. Repita la operación.', 'danger')
        return redirect(url_for('defunciones.importar'))

    folios = {f.id: f for f in Folio.query.filter(Folio.id.in_([i[0] for i in items])).all()}
    guardados = omitidos = 0
    for fid, edad, p14, p22 in items:
        folio = folios.get(fid)
        if folio is None:
            omitidos += 1
            continue
        try:
            accion = guardar_datos(folio, edad, p14, p22, current_user.id,
                                   solo_propios=solo_propios())
        except CapturaError:
            omitidos += 1
            continue
        if accion != 'SIN_CAMBIOS':
            guardados += 1
    db.session.commit()

    mensaje = f'{guardados} {plural(guardados, "registro")} {plural(guardados, "guardado")}'
    if omitidos:
        mensaje += (f'; {omitidos} {plural(omitidos, "omitido")} '
                    '(folio nulo, inexistente, tipo sin captura o capturado por otro usuario)')
    flash(mensaje + '.', 'success' if guardados else 'warning')
    return redirect(url_for('defunciones.index'))
