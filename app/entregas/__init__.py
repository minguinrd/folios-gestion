import json
from datetime import date

from flask import Blueprint, render_template, redirect, url_for, flash, request, jsonify
from flask_login import login_required, current_user
from sqlalchemy.exc import IntegrityError
from app.extensions import db
from app.models.centro import Centro
from app.models.entrega import Entrega
from app.models.entrega_folio import EntregaFolio
from app.models.tipo_certificado import TipoCertificado
from app.entregas.forms import EntregaCreateForm, EntregaEditForm, ImportarEntregaForm
from app.services import import_excel
from app.services import movimientos as mov
from app.services.audit import log_audit
from app.services.mensajes import REFRESQUE_INTENTE
from app.services.queries import anio_solicitado, anios_con_folios, get_or_404
from app.utils import plural, parsear_fecha, quiere_json
from app.decorators import permiso_requerido


entregas_bp = Blueprint('entregas', __name__, url_prefix='/entregas')

HEADERS_FOLIOS = ['folio', 'tipoCert', 'anioCert', 'fecha', 'centro',
                  import_excel.COLUMNA_USUARIO]
MAX_PREVIA_MOSTRAR = 200


@entregas_bp.route('/')
@login_required
def index():
    """Una fila por entrega (encabezado); clic → detalle con sus folios."""
    # parsear_fecha acepta dd/mm/aaaa (lo que envía flatpickr) o ISO;
    # inválido → None: el filtro se ignora y la lista queda completa.
    busqueda = request.args.get('busqueda', '').strip()[:50]
    centro_id = request.args.get('centroId', type=int)
    desde = parsear_fecha(request.args.get('desde', ''))
    hasta = parsear_fecha(request.args.get('hasta', ''))
    # Sin año explícito rige el año en curso, aunque haya búsqueda o fechas.
    anio = anio_solicitado()
    pagination, cantidades = mov.pagina_encabezados(
        EntregaFolio, busqueda=busqueda, centro_id=centro_id, anio=anio,
        desde=desde, hasta=hasta, page=request.args.get('page', 1, type=int))
    centros = Centro.query.filter_by(activo=True).order_by(Centro.name).all()
    return render_template('entregas/index.html', entregas=pagination.items,
                           cantidades=cantidades,
                           pagination=pagination, centros=centros,
                           current_busqueda=busqueda, current_centro=centro_id,
                           current_desde=desde, current_hasta=hasta,
                           anios=anios_con_folios(), current_anio=anio)


@entregas_bp.route('/<int:id>')
@login_required
def detalle(id):
    entrega = get_or_404(Entrega, id)
    registros = mov.registros_de(EntregaFolio, id)
    return render_template('entregas/detalle.html', entrega=entrega, registros=registros,
                           rangos=mov.rangos([r.folio for r in registros]))


@entregas_bp.route('/api/folios-disponibles')
@login_required
def folios_disponibles():
    """Búsqueda paginada de folios disponibles para el select de nueva entrega.

    Evita renderizar un <select> con miles de <option> (antes cargaba todos los
    folios disponibles en cada GET del formulario).
    """
    q = request.args.get('q', '').strip()
    tipo_id = request.args.get('tipo', type=int)
    anio = request.args.get('anio', type=int)
    centro_id = request.args.get('centro', type=int)  # suma los reservados a ese centro
    # limit solo lo manda el create (sin búsqueda pide el total del tipo);
    # sin el parámetro se mantiene el tope de 100 que usa editar entrega.
    limit = min(max(request.args.get('limit', 100, type=int), 1), mov.MAX_FOLIOS_SELECT)
    folios, total = mov.folios_disponibles(q, tipo_id, limit, anio, centro_id)
    response = jsonify(folios)
    # El select puede quedar truncado (total > limit): el JS avisa al usuario.
    response.headers['X-Folios-Total'] = str(total)
    return response


@entregas_bp.route('/create', methods=['GET', 'POST'])
@login_required
@permiso_requerido('entregas.gestionar', hacia='blueprint')
def create():

    form = EntregaCreateForm()
    # choices solo en POST y solo para los folios enviados (validación):
    # en GET el select se llena vía JS contra /api/folios-disponibles.
    seleccionados = request.form.getlist('folio_ids', type=int) if request.method == 'POST' else []
    form.folio_ids.choices = mov.choices_folios_entrega(
        seleccionados, request.form.get('centroId', type=int))
    form.centroId.choices = mov.choices_centros(
        None, placeholder='Seleccione el centro de salud')

    if form.validate_on_submit():
        foliosSeleccionados = form.folio_ids.data
        if not foliosSeleccionados:
            flash('Seleccione al menos un folio.', 'danger')
            return redirect(url_for('entregas.create'))

        try:
            count, omitidos = mov.crear_movimiento(
                modelo=EntregaFolio,
                folio_ids=foliosSeleccionados,
                fecha=form.fechaEntrega.data,
                centro_id=form.centroId.data,
                user=current_user,
                log_audit=log_audit,
                extra={'recibidoPor': form.recibidoPor.data},
                **mov.REGISTRO[EntregaFolio],
            )
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash('Registro duplicado: el folio ya tiene una entrega registrada por otra '
                  'operación. ' + REFRESQUE_INTENTE, 'danger')
            return redirect(url_for('entregas.create'))

        flash(*mov.aviso_registro(EntregaFolio, int(count > 0), count, omitidos))
        return redirect(url_for('entregas.index'))

    tipos = TipoCertificado.query.filter_by(activo=True) \
        .order_by(TipoCertificado.name).all()
    return render_template('entregas/create.html', form=form, tipos=tipos,
                           anios=anios_con_folios(),
                           anio_defecto=date.today().year)


@entregas_bp.route('/plantilla')
@login_required
@permiso_requerido('entregas.importar')
def plantilla():
    tipo = TipoCertificado.query.filter_by(activo=True) \
        .order_by(TipoCertificado.name).first()
    centro = Centro.query.filter_by(activo=True).order_by(Centro.name).first()
    ejemplo = [1000, tipo.name if tipo else 'Tipo de certificado', 2026,
               date.today().strftime('%d/%m/%Y'),
               centro.name if centro else 'Nombre del centro',
               current_user.username]
    return import_excel.respuesta_plantilla(
        'plantilla_entregas.xlsx', HEADERS_FOLIOS, ejemplo)


@entregas_bp.route('/importar', methods=['GET', 'POST'])
@login_required
@permiso_requerido('entregas.importar')
def importar():

    form = ImportarEntregaForm()

    if form.validate_on_submit():
        try:
            filas = import_excel.leer_filas(
                form.archivo.data, HEADERS_FOLIOS,
                import_excel.MAX_FOLIOS_POR_ARCHIVO)
        except import_excel.ImportExcelError as e:
            flash(str(e), 'danger')
            return render_template('entregas/importar.html', form=form)

        preview, payload = mov.resolver_folios_para_importar(
            filas, estado='disponible', excluir_nulos=True)
        total_validos = sum(1 for p in preview if p['error'] is None)
        if not total_validos:
            flash('Ningún folio del archivo está disponible para entrega.', 'danger')
        centros_nombre = ', '.join(sorted(
            {p['centro'] for p in preview if p['error'] is None and p['centro']}))
        return render_template(
            'entregas/importar.html', form=form, preview=preview,
            payload_json=json.dumps(payload), total_validas=total_validos,
            max_mostrar=MAX_PREVIA_MOSTRAR,
            centros_nombre=centros_nombre,
        )
    return render_template('entregas/importar.html', form=form)


@entregas_bp.route('/importar/confirmar', methods=['POST'])
@login_required
@permiso_requerido('entregas.importar')
def importar_confirmar():

    items, error = import_excel.parsear_confirmacion(request.form.get('payload'))
    if error:
        flash(error, 'danger')
        return redirect(url_for('entregas.importar'))

    try:
        encabezados, count, omitidos = mov.registrar_importacion(
            EntregaFolio, items, actor=current_user, log_audit=log_audit)
        db.session.commit()
    except mov.ErrorImportacion as e:  # rechaza antes de escribir nada
        flash(str(e), e.categoria)
        return redirect(url_for('entregas.importar'))
    except IntegrityError:
        db.session.rollback()
        flash('Registro duplicado: el folio ya tiene una entrega registrada por otra '
              'operación. ' + REFRESQUE_INTENTE, 'danger')
        return redirect(url_for('entregas.index'))

    flash(*mov.aviso_registro(EntregaFolio, encabezados, count, omitidos))
    return redirect(url_for('entregas.index'))


@entregas_bp.route('/<int:id>/api/folios')
@login_required
@permiso_requerido('entregas.gestionar', hacia='blueprint')
def api_folios_edicion(id):
    """Editor de folios de la entrega: los que puede tener (suyos + disponibles)
    y los del tipo/año que ya están en otra entrega (superposición)."""
    entrega = get_or_404(Entrega, id)
    libres, ocupados = mov.candidatos_edicion(
        EntregaFolio, entrega, request.args.get('tipo', type=int),
        request.args.get('anio', type=int))
    return jsonify(libres=libres, ocupados=ocupados)


@entregas_bp.route('/<int:id>/edit', methods=['GET', 'POST'])
@login_required
@permiso_requerido('entregas.gestionar', hacia='blueprint')
def edit(id):
    """Edita la entrega completa: encabezado (fecha, centro y recibió de TODOS
    sus folios) y, si el form trae `editar_folios`, sus rangos de folios (el
    panel de Inspecciones solo manda el encabezado: los folios no se tocan)."""
    entrega = get_or_404(Entrega, id)
    registros = mov.registros_de(EntregaFolio, id)

    form = EntregaEditForm()
    form.centroId.choices = mov.choices_centros(entrega.centroId)
    edita_folios = request.method == 'POST' and request.form.get('editar_folios') == '1'

    def pagina():
        return render_template('entregas/edit.html', form=form, entrega=entrega,
                               registros=registros, **mov.contexto_editor(registros))

    def respuesta_error(error):
        if quiere_json():
            return jsonify(ok=False, error=error), 400
        flash(error, 'danger')
        return pagina()

    if request.method == 'GET':
        form.fechaEntrega.data = entrega.fecha
        form.centroId.data = entrega.centroId
        form.recibidoPor.data = entrega.recibidoPor
        if quiere_json():
            return jsonify(ok=True, campos_html=render_template(
                'entregas/_form.html', form=form, entrega=entrega, registros=registros))

    if form.validate_on_submit():
        try:
            agregados, quitados = mov.editar_encabezado(
                EntregaFolio, entrega, fecha=form.fechaEntrega.data,
                centro_id=form.centroId.data, recibido_por=form.recibidoPor.data,
                folio_ids=request.form.getlist('folio_ids', type=int) if edita_folios else None,
                rangos_pedidos=mov.leer_rangos(request.form.get('rangos')) if edita_folios else (),
                actor=current_user, log_audit=log_audit)
            db.session.commit()
        except mov.ErrorEdicion as e:
            db.session.rollback()
            return respuesta_error(str(e))
        except IntegrityError:
            db.session.rollback()
            return respuesta_error('Conflicto de concurrencia al actualizar la entrega. '
                                   'Refresque la lista e intente de nuevo.')

        if quiere_json():
            return jsonify(ok=True)
        flash('Entrega actualizada exitosamente'
              + mov.resumen_cambios(agregados, quitados, 'disponible') + '.', 'success')
        return redirect(url_for('entregas.detalle', id=entrega.id))

    if quiere_json():
        return jsonify(ok=False, errores={k: v[0]
                                         for k, v in form.errors.items()}), 400
    return pagina()


@entregas_bp.route('/<int:id>/anular', methods=['POST'])
@login_required
@permiso_requerido('entregas.anular', hacia='blueprint')
def anular(id):
    """Deshace una entrega completa registrada por error (todos sus rangos);
    sus folios vuelven a estar disponibles. Todo o nada (mov.anular)."""
    entrega = get_or_404(Entrega, id)
    try:
        count = mov.anular(EntregaFolio, entrega, actor=current_user, log_audit=log_audit)
        db.session.commit()
    except mov.ErrorEdicion as e:
        db.session.rollback()
        flash(str(e), 'danger')
        return redirect(url_for('entregas.detalle', id=id))
    flash(f'Entrega #{id} anulada: {count} '
          f'{plural(count, "folio vuelve", "folios vuelven")} a su estado anterior '
          '(disponible, o reservado si tiene memorándum).', 'success')
    return redirect(url_for('entregas.index'))


from app.entregas import memos  # noqa: E402,F401  (rutas /entregas/memos)
