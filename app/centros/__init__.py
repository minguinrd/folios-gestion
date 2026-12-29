import json
import re

from flask import (Blueprint, render_template, redirect, url_for, flash,
                   make_response, request, abort, jsonify)
from flask_login import login_required, current_user
from werkzeug.utils import secure_filename
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models.centro import Centro
from app.models.folio import Folio
from app.models.entrega_folio import EntregaFolio
from app.models.devolucion_folio import DevolucionFolio
from app.models.centro_objetivo import CentroObjetivo
from app.models.tipo_certificado import TipoCertificado
from app.centros.forms import CentroForm, ImportarCentroForm
from app.services import import_excel
from app.services.audit import log_audit
from app.services.pdf import pdf_de_plantilla
from app.services.queries import anio_solicitado, anios_con_folios, get_or_404
from app.services.sugeridos import parametros as parametros_sugeridos, sugerencias_centro
from app.services.excel import neutralizar_formulas
from app.decorators import permiso_requerido
from app.extensions import login_manager
from app.services.permisos import puede
from app.utils import plural
from datetime import date
from io import BytesIO
from sqlalchemy import func
from sqlalchemy.orm import selectinload


centros_bp = Blueprint('centros', __name__, url_prefix='/centros')


def tiene_acceso(user=None):
    """Admin o usuario con grant de ver, gestionar o importar centros (default: admin)."""
    return any(puede(f'centros.{accion}', user) for accion in ('ver', 'gestionar', 'importar'))


@centros_bp.before_request
def _exigir_acceso():
    """Un solo gate para el módulo; el sugerido lo usa Nueva entrega (operadores)."""
    if not current_user.is_authenticated:
        return login_manager.unauthorized()
    if request.endpoint == 'centros.api_sugeridos':
        return None
    if not tiene_acceso():
        flash('No tiene permisos para acceder a esta sección.', 'danger')
        return redirect(url_for('dashboard.index'))

# Importación de centros: columnas exactas de la plantilla y tope de filas.
HEADERS_CENTROS = ['nombre', 'telefono', 'direccion']
MAX_CENTROS_POR_ARCHIVO = 500

# Pestañas del detalle → valor de ?vista= en sus exportaciones.
VISTAS_DETALLE = ('pendientes', 'todos', 'devueltos')


def _vista_detalle():
    """?vista= de los exports del detalle: None (export completo) o clave.

    Valor desconocido → 400. Se valida ANTES de generar nada (y de importar
    weasyprint, que sin pango revienta con OSError en el venv local).
    """
    vista = request.args.get('vista', '').strip()
    if not vista:
        return None
    if vista not in VISTAS_DETALLE:
        abort(400, description='Vista de exportación inválida.')
    return vista

# Carga anticipada de lo que los listados/exportaciones recorren fila a fila.
# Se construyen en runtime: los backrefs (folio/centro/usuario) se configuran
# al primer uso de los mappers, no al importar el módulo.
def _eager_entrega():
    return (
        selectinload(EntregaFolio.folio).selectinload(Folio.tipo_cert),
        selectinload(EntregaFolio.folio).selectinload(Folio.devolucion)
            .selectinload(DevolucionFolio.usuario),
        selectinload(EntregaFolio.usuario),
    )


def _eager_devolucion():
    return (
        selectinload(DevolucionFolio.folio).selectinload(Folio.tipo_cert),
        selectinload(DevolucionFolio.folio).selectinload(Folio.entrega),
        selectinload(DevolucionFolio.usuario),
    )


def _datos_del_centro(centro_id, anio):
    """Entregas, pendientes y devoluciones de un centro: detail y ambos exports.

    `anio` es el año del folio (None = todos), no el de la entrega o devolución."""
    entregas = EntregaFolio.query.options(*_eager_entrega())\
        .filter_by(centroId=centro_id).order_by(EntregaFolio.fechaEntrega.desc())
    devueltos = DevolucionFolio.query.options(*_eager_devolucion())\
        .filter_by(centroId=centro_id).order_by(DevolucionFolio.fechaDevolucion.desc())
    if anio is not None:
        entregas = entregas.filter(EntregaFolio.folio.has(Folio.anioCert == anio))
        devueltos = devueltos.filter(DevolucionFolio.folio.has(Folio.anioCert == anio))
    entregas, devueltos = entregas.all(), devueltos.all()

    # Misma consulta de devoluciones para ambos usos (antes se pedía dos veces).
    folios_devueltos_ids = {d.folio_id for d in devueltos}
    pendientes = [e for e in entregas if e.folio_id not in folios_devueltos_ids]

    return entregas, pendientes, devueltos


def _pendientes_de_otros_anios(centro_id, anio):
    """Pendientes del centro que el filtro de año deja fuera (0 con «Todos»)."""
    if anio is None:
        return 0
    devueltos = db.session.query(DevolucionFolio.folio_id).filter_by(centroId=centro_id)
    return EntregaFolio.query.filter_by(centroId=centro_id).filter(
        EntregaFolio.folio.has(Folio.anioCert != anio),
        EntregaFolio.folio_id.notin_(devueltos)).count()


def _secciones_detalle(entregas, pendientes, devueltos, hoy):
    """{vista: (hoja Excel, título PDF, texto sin filas, columnas, filas)}:
    los mismos datos para el Excel y el PDF del detalle."""
    def dmy(f):
        return f.strftime('%d/%m/%Y')

    def tipo(folio):
        return folio.tipo_cert.name if folio.tipo_cert else ''

    def usuario(registro):
        return registro.usuario.username if registro.usuario else ''

    def devolucion(folio):
        return folio.devolucion

    return {
        'pendientes': (
            'Pendientes', 'Pendientes de Devolución', 'No hay folios pendientes',
            ['Folio', 'Tipo Certificado', 'Fecha Entrega', 'Entregado por', 'Días en Centro'],
            [[e.folio.folio, tipo(e.folio), dmy(e.fechaEntrega), usuario(e),
              (hoy - e.fechaEntrega).days] for e in pendientes],
        ),
        'todos': (
            'Todos Entregados', 'Todos Entregados', 'No hay entregas registradas',
            ['Folio', 'Tipo Certificado', 'Estado', 'F. Entrega', 'Entregado por',
             'F. Devolución', 'Recibido Por'],
            [[e.folio.folio, tipo(e.folio), e.folio.estado, dmy(e.fechaEntrega), usuario(e),
              (dmy(devolucion(e.folio).fechaDevolucion)
               if devolucion(e.folio) and devolucion(e.folio).fechaDevolucion else '-'),
              (devolucion(e.folio).usuario.username
               if devolucion(e.folio) and devolucion(e.folio).usuario else '-')]
             for e in entregas],
        ),
        'devueltos': (
            'Devueltos', 'Devueltos', 'No hay devoluciones registradas',
            ['Folio', 'Tipo Certificado', 'F. Entrega', 'F. Devolución',
             'Recibido Por', 'Días en Centro'],
            [[d.folio.folio, tipo(d.folio),
              dmy(d.folio.entrega.fechaEntrega) if d.folio.entrega else '-',
              dmy(d.fechaDevolucion), usuario(d),
              (d.fechaDevolucion - d.folio.entrega.fechaEntrega).days if d.folio.entrega else 0]
             for d in devueltos],
        ),
    }


def _con_dias(fila):
    """Última columna (días) con su unidad, como la muestra el PDF."""
    return [*fila[:-1], f'{fila[-1]} días']


def _ultimos_por_centro():
    """(ultima_entrega, ultima_devolucion): {centroId: date} con el MAX de cada tabla."""
    entregas = dict(
        db.session.query(EntregaFolio.centroId,
                         func.max(EntregaFolio.fechaEntrega))
        .group_by(EntregaFolio.centroId).all())
    devoluciones = dict(
        db.session.query(DevolucionFolio.centroId,
                         func.max(DevolucionFolio.fechaDevolucion))
        .group_by(DevolucionFolio.centroId).all())
    return entregas, devoluciones


@centros_bp.route('/')
@login_required
def index():
    centros = Centro.query.order_by(Centro.name).all()
    ultima_entrega, ultima_devolucion = _ultimos_por_centro()
    return render_template('centros/index.html', centros=centros,
                           ultima_entrega=ultima_entrega,
                           ultima_devolucion=ultima_devolucion)


@centros_bp.route('/<int:id>/detail')
@login_required
def detail(id):
    centro = get_or_404(Centro, id)

    anio = anio_solicitado()
    entregas, pendientes, devueltos = _datos_del_centro(id, anio)

    hoy = date.today()
    ventana, cobertura = parametros_sugeridos()

    return render_template('centros/detail.html',
        centro=centro,
        entregas=entregas,
        pendientes=pendientes,
        devueltos=devueltos,
        anio=anio,
        anios=anios_con_folios(),
        pendientes_otros_anios=_pendientes_de_otros_anios(id, anio),
        hoy=hoy,
        sugerencias=sugerencias_centro(id, hoy),
        ventana_meses=ventana,
        cobertura_meses=cobertura,
    )


@centros_bp.route('/<int:id>/api/sugeridos')
@login_required
def api_sugeridos(id):
    """Sugerido por tipo para el formulario de entrega (solo ayuda visual)."""
    get_or_404(Centro, id)
    return jsonify(sugerencias_centro(id))


OBJETIVO_MAX = 100000
# ASCII estricto: str.isdigit() acepta '²' y luego int() lanza (500).
ENTERO_RE = re.compile(r'^[0-9]{1,6}$')


def _aplicar_objetivo(centro_id, tipo_id, valor, fila):
    """Deja el objetivo manual de (centro, tipo) en `valor` (None = automático:
    borra la fila) con auditoría. Devuelve True si cambió algo. No hace commit.
    Única vía de escritura: la usan Ajustar objetivos y la importación."""
    if valor is None and fila is not None:
        log_audit(current_user.id, 'DELETE', 'centro_objetivos', fila.id,
                  fila.to_dict(), None)
        db.session.delete(fila)
        return True
    if valor is not None and fila is None:
        fila = CentroObjetivo(centroId=centro_id, tipoCert_id=tipo_id,
                              cantidad=valor, userId=current_user.id)
        db.session.add(fila)
        db.session.flush()
        log_audit(current_user.id, 'INSERT', 'centro_objetivos', fila.id,
                  None, fila.to_dict())
        return True
    if valor is not None and fila.cantidad != valor:
        antes = fila.to_dict()
        fila.cantidad = valor
        fila.userId = current_user.id
        log_audit(current_user.id, 'UPDATE', 'centro_objetivos', fila.id,
                  antes, fila.to_dict())
        return True
    return False


@centros_bp.route('/<int:id>/objetivos', methods=['GET', 'POST'])
@permiso_requerido('centros.gestionar')
def objetivos(id):
    """Existencia objetivo manual por tipo: vacío = cálculo automático."""
    centro = get_or_404(Centro, id)
    tipos = TipoCertificado.query.filter_by(activo=True) \
        .order_by(TipoCertificado.name).all()
    actuales = {o.tipoCert_id: o for o in
                CentroObjetivo.query.filter_by(centroId=id).all()}

    if request.method == 'POST':
        nuevos, errores = {}, []
        for tipo in tipos:
            crudo = (request.form.get(f'objetivo_{tipo.id}') or '').strip()
            if crudo == '':
                nuevos[tipo.id] = None
                continue
            if not ENTERO_RE.match(crudo) or int(crudo) > OBJETIVO_MAX:
                errores.append(f'{tipo.name}: ingrese un entero entre 0 y {OBJETIVO_MAX} '
                               'o déjelo vacío.')
                continue
            nuevos[tipo.id] = int(crudo)
        if errores:
            for error in errores:
                flash(error, 'danger')
            return render_template('centros/objetivos.html', centro=centro,
                                   tipos=tipos, valores=request.form), 400

        cambios = sum(_aplicar_objetivo(id, tipo.id, nuevos[tipo.id], actuales.get(tipo.id))
                      for tipo in tipos)
        db.session.commit()
        if cambios:
            flash(f'{cambios} {plural(cambios, "objetivo")} '
                  f'{plural(cambios, "actualizado")}.', 'success')
        else:
            flash('Sin cambios en los objetivos.', 'info')
        return redirect(url_for('centros.detail', id=id))

    valores = {f'objetivo_{tid}': str(o.cantidad) for tid, o in actuales.items()}
    return render_template('centros/objetivos.html', centro=centro,
                           tipos=tipos, valores=valores)


# --- importar existencia objetivo (centro · tipo · cantidad) ---

HEADERS_OBJETIVOS = ['centro', 'tipo', 'cantidad']
MAX_OBJETIVOS_POR_ARCHIVO = 5000


def _validar_filas_objetivos(filas):
    """(preview, payload) de la importación de objetivos.

    Centro (activo) y tipo (activo) por nombre, sin distinguir mayúsculas.
    Cantidad vacía = volver al cálculo automático; si no, entero 0..OBJETIVO_MAX.
    Un par (centro, tipo) repetido en el archivo invalida la fila.
    """
    centros = {c.name.strip().lower(): c for c in Centro.query.filter_by(activo=True)}
    tipos = {t.name.strip().lower(): t for t in TipoCertificado.query.filter_by(activo=True)}
    actuales = {(o.centroId, o.tipoCert_id): o.cantidad for o in CentroObjetivo.query}
    vistos = set()
    preview, payload = [], []
    for n, row in enumerate(filas, 1):
        nombre_centro = str(row.get('centro') or '').strip()
        nombre_tipo = str(row.get('tipo') or '').strip()
        crudo = row.get('cantidad')
        vacia = crudo is None or str(crudo).strip() == ''
        cantidad = None if vacia else import_excel.a_entero(crudo)
        centro = centros.get(nombre_centro.lower())
        tipo = tipos.get(nombre_tipo.lower())

        error = None
        if centro is None:
            error = (f'Centro desconocido o inactivo: {nombre_centro}.'
                     if nombre_centro else 'Centro vacío.')
        elif tipo is None:
            error = (f'Tipo desconocido o inactivo: {nombre_tipo}.'
                     if nombre_tipo else 'Tipo vacío.')
        elif not vacia and (cantidad is None or not 0 <= cantidad <= OBJETIVO_MAX):
            error = f'Cantidad inválida: use un entero entre 0 y {OBJETIVO_MAX} o déjela vacía.'
        elif (centro.id, tipo.id) in vistos:
            error = 'Centro y tipo repetidos en el archivo.'

        actual = actuales.get((centro.id, tipo.id)) if centro and tipo else None
        if error is None:
            vistos.add((centro.id, tipo.id))
            payload.append({'centroId': centro.id, 'tipoId': tipo.id, 'cantidad': cantidad})
        preview.append({'n': n, 'centro': nombre_centro or '?', 'tipo': nombre_tipo or '?',
                        'actual': actual, 'cantidad': cantidad, 'error': error,
                        'cambia': error is None and actual != cantidad})
    return preview, payload


def _payload_objetivos(raw):
    """Hidden del confirm → lista saneada de (centro_id, tipo_id, cantidad|None),
    o None si trae datos ajenos (el hidden es editable)."""
    try:
        datos = json.loads(raw or '')
    except (TypeError, ValueError):
        return None
    if not isinstance(datos, list) or not datos or len(datos) > MAX_OBJETIVOS_POR_ARCHIVO:
        return None
    limpio = []
    for item in datos:
        if not isinstance(item, dict):
            return None
        cid, tid, cant = item.get('centroId'), item.get('tipoId'), item.get('cantidad')
        if (type(cid) is not int or type(tid) is not int
                or not (cant is None or (type(cant) is int and 0 <= cant <= OBJETIVO_MAX))):
            return None
        limpio.append((cid, tid, cant))
    return limpio


@centros_bp.route('/objetivos/plantilla')
@permiso_requerido('centros.gestionar')
def objetivos_plantilla():
    """Plantilla prellenada: todos los centros y tipos activos con su objetivo
    manual actual (vacío = automático), para editar y volver a subir."""
    centros = Centro.query.filter_by(activo=True).order_by(Centro.name).all()
    tipos = TipoCertificado.query.filter_by(activo=True).order_by(TipoCertificado.name).all()
    actuales = {(o.centroId, o.tipoCert_id): o.cantidad for o in CentroObjetivo.query}
    filas = [[c.name, t.name, actuales.get((c.id, t.id))] for c in centros for t in tipos]
    if not filas:
        filas = [['Hospital General', 'Defunciones', 50]]
    return import_excel.respuesta_plantilla(
        'plantilla_objetivos.xlsx', HEADERS_OBJETIVOS, *filas)


@centros_bp.route('/objetivos/importar', methods=['GET', 'POST'])
@permiso_requerido('centros.gestionar')
def objetivos_importar():
    form = ImportarCentroForm()
    if form.validate_on_submit():
        try:
            filas = import_excel.leer_filas(
                form.archivo.data, HEADERS_OBJETIVOS, MAX_OBJETIVOS_POR_ARCHIVO)
        except import_excel.ImportExcelError as e:
            flash(str(e), 'danger')
            return render_template('centros/importar_objetivos.html', form=form)
        preview, payload = _validar_filas_objetivos(filas)
        total_validas = sum(1 for p in preview if p['error'] is None)
        if not total_validas:
            flash('Ninguna fila del archivo es válida.', 'danger')
        return render_template(
            'centros/importar_objetivos.html', form=form, preview=preview,
            payload_json=json.dumps(payload), total_validas=total_validas,
            total_cambios=sum(1 for p in preview if p['cambia']), max_mostrar=500)
    return render_template('centros/importar_objetivos.html', form=form)


@centros_bp.route('/objetivos/importar/confirmar', methods=['POST'])
@permiso_requerido('centros.gestionar')
def objetivos_importar_confirmar():
    payload = _payload_objetivos(request.form.get('payload'))
    if payload is None:
        flash('Datos de importación inválidos. Repita la operación.', 'danger')
        return redirect(url_for('centros.objetivos_importar'))
    # Revalida contra la DB: centro o tipo pudieron desactivarse desde la vista previa.
    centros = {c.id for c in Centro.query.filter_by(activo=True)}
    tipos = {t.id for t in TipoCertificado.query.filter_by(activo=True)}
    actuales = {(o.centroId, o.tipoCert_id): o for o in CentroObjetivo.query}
    cambios, omitidos, vistos = 0, 0, set()
    for cid, tid, cantidad in payload:
        if cid not in centros or tid not in tipos or (cid, tid) in vistos:
            omitidos += 1
            continue
        vistos.add((cid, tid))
        cambios += _aplicar_objetivo(cid, tid, cantidad, actuales.get((cid, tid)))
    db.session.commit()
    mensaje = f'{cambios} {plural(cambios, "objetivo")} {plural(cambios, "actualizado")}.'
    if omitidos:
        flash(f'{mensaje} {omitidos} {plural(omitidos, "fila")} '
              f'{plural(omitidos, "omitida")} (centro o tipo ya no activo).', 'warning')
    else:
        flash(mensaje if cambios else 'Sin cambios en los objetivos.',
              'success' if cambios else 'info')
    return redirect(url_for('centros.index'))


@centros_bp.route('/create', methods=['GET', 'POST'])
@permiso_requerido('centros.gestionar')
def create():
    form = CentroForm()
    if form.validate_on_submit():
        # Unicidad de nombre (case-insensitive), igual que en la importación:
        # sin esto los duplicados aparecen indistinguibles en cada select.
        if form.name.data.strip().lower() in _nombres_existentes():
            flash('Ya existe un centro con ese nombre.', 'danger')
            return render_template('centros/create.html', form=form)
        centro = Centro(
            name=form.name.data,
            telefono=form.telefono.data,
            direccion=form.direccion.data,
            activo=True,  # el alta no muestra la casilla: llegaría como False
        )
        db.session.add(centro)
        db.session.flush()
        log_audit(current_user.id, 'INSERT', 'centros', centro.id, None, centro.to_dict())
        db.session.commit()
        flash('Centro creado exitosamente.', 'success')
        return redirect(url_for('centros.index'))
    return render_template('centros/create.html', form=form)


@centros_bp.route('/<int:id>/edit', methods=['GET', 'POST'])
@permiso_requerido('centros.gestionar')
def edit(id):
    centro = get_or_404(Centro, id)
    datos_anteriores = centro.to_dict()
    form = CentroForm(obj=centro)
    if form.validate_on_submit():
        clave = form.name.data.strip().lower()
        if clave in _nombres_existentes() and clave != (centro.name or '').strip().lower():
            flash('Ya existe un centro con ese nombre.', 'danger')
            return render_template('centros/edit.html', form=form, centro=centro)
        centro.name = form.name.data
        centro.telefono = form.telefono.data
        centro.direccion = form.direccion.data
        # Permite reactivar: delete solo pone activo=False y no había
        # ninguna vida para volver a activo=True.
        centro.activo = form.activo.data
        log_audit(current_user.id, 'UPDATE', 'centros', centro.id, datos_anteriores, centro.to_dict())
        db.session.commit()
        flash('Centro actualizado exitosamente.', 'success')
        return redirect(url_for('centros.index'))
    return render_template('centros/edit.html', form=form, centro=centro)


@centros_bp.route('/<int:id>/delete', methods=['POST'])
@permiso_requerido('centros.gestionar')
def delete(id):
    centro = get_or_404(Centro, id)
    datos_anteriores = centro.to_dict()
    centro.activo = False
    log_audit(current_user.id, 'DELETE', 'centros', centro.id, datos_anteriores, None)
    db.session.commit()
    flash('Centro desactivado exitosamente.', 'success')
    return redirect(url_for('centros.index'))


def _nombres_existentes():
    return {nombre.strip().lower()
            for (nombre,) in db.session.query(Centro.name).all() if nombre}


def _validar_filas_centros(filas):
    """Valida cada fila contra la DB y entre sí.

    Devuelve (preview, payload): preview con una entrada por fila; payload solo
    con las filas válidas, saneado para el hidden de confirmación. El nombre se
    compara en minúsculas sin distinguir mayúsculas: duplicado en la DB (incluye
    inactivos) o repetido dentro del archivo → fila inválida.
    """
    existentes = _nombres_existentes()
    vistos = set()
    preview, payload = [], []
    for n, row in enumerate(filas, 1):
        nombre = str(row.get('nombre') or '').strip()
        telefono = str(row.get('telefono') or '').strip()
        direccion = str(row.get('direccion') or '').strip()
        clave = nombre.lower()

        error = None
        if not nombre:
            error = 'Nombre vacío.'
        elif not 3 <= len(nombre) <= 255:
            error = 'El nombre debe tener entre 3 y 255 caracteres.'
        elif len(telefono) > 50:
            error = 'El teléfono no puede superar 50 caracteres.'
        elif len(direccion) > 255:
            error = 'La dirección no puede superar 255 caracteres.'
        elif clave in existentes:
            error = f'Centro ya existe: {nombre}.'
        elif clave in vistos:
            error = 'Nombre repetido en el archivo.'

        if error is None:
            vistos.add(clave)
            payload.append({'nombre': nombre, 'telefono': telefono,
                            'direccion': direccion})
        preview.append({'n': n, 'nombre': nombre or '?',
                        'telefono': telefono, 'direccion': direccion,
                        'error': error})
    return preview, payload


def _payload_centros(raw):
    """Hidden input del confirm → lista saneada, o None si hay datos ajenos."""
    try:
        datos = json.loads(raw or '')
    except (TypeError, ValueError):
        return None
    if not isinstance(datos, list) or not datos or len(datos) > MAX_CENTROS_POR_ARCHIVO:
        return None
    limpio = []
    for item in datos:
        if not isinstance(item, dict):
            return None
        try:
            nombre = str(item['nombre']).strip()
            telefono = str(item['telefono']).strip()
            direccion = str(item['direccion']).strip()
        except (KeyError, TypeError):
            return None
        if not 3 <= len(nombre) <= 255 or len(telefono) > 50 or len(direccion) > 255:
            return None
        limpio.append({'nombre': nombre, 'telefono': telefono,
                       'direccion': direccion})
    return limpio


@centros_bp.route('/plantilla')
@login_required
@permiso_requerido('centros.importar')
def plantilla():
    ejemplo = ['Hospital General', '555555', 'Calle 1 #2']
    return import_excel.respuesta_plantilla(
        'plantilla_centros.xlsx', HEADERS_CENTROS, ejemplo)


@centros_bp.route('/importar', methods=['GET', 'POST'])
@login_required
@permiso_requerido('centros.importar')
def importar():
    form = ImportarCentroForm()
    if form.validate_on_submit():
        try:
            filas = import_excel.leer_filas(
                form.archivo.data, HEADERS_CENTROS, MAX_CENTROS_POR_ARCHIVO)
        except import_excel.ImportExcelError as e:
            flash(str(e), 'danger')
            return render_template('centros/importar.html', form=form)

        preview, payload = _validar_filas_centros(filas)
        total_validas = sum(1 for p in preview if p['error'] is None)
        if not total_validas:
            flash('Ninguna fila del archivo es válida.', 'danger')
        return render_template(
            'centros/importar.html', form=form, preview=preview,
            payload_json=json.dumps(payload), total_validas=total_validas,
            max_mostrar=200,
        )
    return render_template('centros/importar.html', form=form)


@centros_bp.route('/importar/confirmar', methods=['POST'])
@login_required
@permiso_requerido('centros.importar')
def importar_confirmar():
    payload = _payload_centros(request.form.get('payload'))
    if payload is None:
        flash('Datos de importación inválidos. Repita la operación.', 'danger')
        return redirect(url_for('centros.importar'))

    # Revalida contra la DB: el hidden es editable por el usuario.
    existentes = _nombres_existentes()
    creados = 0
    fallidos = []
    for item in payload:
        clave = item['nombre'].lower()
        if clave in existentes:
            fallidos.append(f"{item['nombre']}: ya existe.")
            continue
        try:
            centro = Centro(name=item['nombre'], telefono=item['telefono'],
                            direccion=item['direccion'], activo=True)
            db.session.add(centro)
            db.session.flush()
            log_audit(current_user.id, 'INSERT', 'centros', centro.id, None,
                      centro.to_dict())
            db.session.commit()
            existentes.add(clave)
            creados += 1
        except IntegrityError:
            db.session.rollback()
            fallidos.append(f"{item['nombre']}: conflicto al guardar.")

    resumen = (f'{creados} {plural(creados, "centro")} '
               f'{plural(creados, "creado")}.')
    if fallidos:
        detalle = '; '.join(fallidos[:5]) + (' …' if len(fallidos) > 5 else '')
        flash(f'{resumen} {len(fallidos)} fila(s) fallaron: {detalle}', 'warning')
    elif not creados:
        flash('Ningún centro pudo importarse. Repita la operación.', 'danger')
    else:
        flash(resumen, 'success')
    return redirect(url_for('centros.index'))


@centros_bp.route('/export/excel')
@login_required
def export_lista_excel():
    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment, PatternFill

    centros = Centro.query.order_by(Centro.name).all()
    ultima_entrega, ultima_devolucion = _ultimos_por_centro()

    wb = Workbook()
    ws = wb.active
    ws.title = 'Centros'

    headers = ['#', 'Nombre', 'Teléfono', 'Dirección', 'Última entrega',
               'Última devolución', 'Estado']
    header_font = Font(bold=True, color='FFFFFF')
    header_fill = PatternFill(start_color='0D6EFD', end_color='0D6EFD', fill_type='solid')
    header_align = Alignment(horizontal='center')
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_align

    for row, c in enumerate(centros, 2):
        e = ultima_entrega.get(c.id)
        d = ultima_devolucion.get(c.id)
        ws.cell(row=row, column=1, value=c.id)
        ws.cell(row=row, column=2, value=c.name)
        ws.cell(row=row, column=3, value=c.telefono or '')
        ws.cell(row=row, column=4, value=c.direccion or '')
        ws.cell(row=row, column=5, value=e.strftime('%d/%m/%Y') if e else '')
        ws.cell(row=row, column=6, value=d.strftime('%d/%m/%Y') if d else '')
        ws.cell(row=row, column=7, value='Activo' if c.activo else 'Inactivo')

    for col in ws.columns:
        max_length = max(len(str(cell.value or '')) for cell in col)
        ws.column_dimensions[col[0].column_letter].width = max_length + 2

    output = BytesIO()
    neutralizar_formulas(wb)  # nunca escribir '=...' como fórmula (inyección al abrir)
    wb.save(output)
    output.seek(0)

    response = make_response(output.getvalue())
    response.headers['Content-Type'] = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    response.headers['Content-Disposition'] = 'attachment; filename=centros.xlsx'
    return response


@centros_bp.route('/export/pdf')
@login_required
def export_lista_pdf():
    centros = Centro.query.order_by(Centro.name).all()
    ultima_entrega, ultima_devolucion = _ultimos_por_centro()

    def dmy(f):
        return f.strftime('%d/%m/%Y') if f else '-'

    filas = [[c.id, c.name, c.telefono or '-', c.direccion or '-',
              dmy(ultima_entrega.get(c.id)), dmy(ultima_devolucion.get(c.id)),
              'Activo' if c.activo else 'Inactivo'] for c in centros]
    pdf = pdf_de_plantilla(
        'pdf/tabla.html', 'Gestión de Centros de Salud', letra_tabla='10px', filas=filas,
        columnas=['#', 'Nombre', 'Teléfono', 'Dirección', 'Última entrega',
                  'Última devolución', 'Estado'])

    response = make_response(pdf)
    response.headers['Content-Type'] = 'application/pdf'
    response.headers['Content-Disposition'] = 'attachment; filename=centros.pdf'
    return response


@centros_bp.route('/<int:id>/export/excel')
@login_required
def export_excel(id):
    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment, PatternFill

    centro = get_or_404(Centro, id)
    vista = _vista_detalle()

    entregas, pendientes, devueltos = _datos_del_centro(id, anio_solicitado())

    wb = Workbook()

    header_font = Font(bold=True, color='FFFFFF')
    header_fill = PatternFill(start_color='0D6EFD', end_color='0D6EFD', fill_type='solid')
    header_align = Alignment(horizontal='center')

    def add_sheet(titulo, headers, filas, activa=False):
        """Hoja con header formateado, filas y ancho automático de columnas."""
        ws = wb.active if activa else wb.create_sheet()
        ws.title = titulo
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=header)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_align
        for row, valores in enumerate(filas, 2):
            for col, valor in enumerate(valores, 1):
                ws.cell(row=row, column=col, value=valor)
        for col in ws.columns:
            max_length = max(len(str(cell.value or '')) for cell in col)
            ws.column_dimensions[col[0].column_letter].width = max_length + 2

    secciones = _secciones_detalle(entregas, pendientes, devueltos, date.today())
    # vista → solo esa hoja; sin vista → las 3 (export completo, como siempre).
    for i, clave in enumerate(VISTAS_DETALLE if vista is None else (vista,)):
        hoja, _titulo_pdf, _vacio, headers, filas = secciones[clave]
        add_sheet(hoja, headers, filas, activa=(i == 0))

    output = BytesIO()
    neutralizar_formulas(wb)  # nunca escribir '=...' como fórmula (inyección al abrir)
    wb.save(output)
    output.seek(0)

    response = make_response(output.getvalue())
    response.headers['Content-Type'] = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    # El nombre del centro es dato de usuario: con newline/acentos/quotes el
    # header crudo tiraba ValueError en werkzeug → 500 para todos.
    nombre = secure_filename(f'centro_{centro.name}') or 'centro'
    response.headers.set('Content-Disposition', 'attachment',
                         filename=f'{nombre}_{date.today().strftime("%Y%m%d")}.xlsx')
    return response


@centros_bp.route('/<int:id>/export/pdf')
@login_required
def export_pdf(id):
    centro = get_or_404(Centro, id)
    # 400 para vista inválida ANTES de importar weasyprint: sin pango la
    # importación revienta con OSError en el venv local y el 400 nunca se vería.
    vista = _vista_detalle()

    anio = anio_solicitado()
    entregas, pendientes, devueltos = _datos_del_centro(id, anio)
    secciones = _secciones_detalle(entregas, pendientes, devueltos, date.today())
    # vista → solo esa sección; sin vista → las 3 (export completo, como siempre).
    pdf = pdf_de_plantilla(
        'pdf/centro_detalle.html', f'Detalle del Centro: {centro.name}', centro=centro, anio=anio,
        secciones=[{'titulo': titulo, 'vacio': vacio, 'columnas': columnas,
                    'filas': [_con_dias(f) if columnas[-1] == 'Días en Centro' else f
                              for f in filas]}
                   for _hoja, titulo, vacio, columnas, filas in
                   (secciones[c] for c in (VISTAS_DETALLE if vista is None else (vista,)))])

    response = make_response(pdf)
    response.headers['Content-Type'] = 'application/pdf'
    nombre = secure_filename(f'centro_{centro.name}') or 'centro'
    response.headers.set('Content-Disposition', 'attachment',
                         filename=f'{nombre}_{date.today().strftime("%Y%m%d")}.pdf')
    return response
