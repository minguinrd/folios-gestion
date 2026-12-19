import json
from datetime import date

from flask import Blueprint, render_template, redirect, url_for, flash, request, jsonify
from flask_login import login_required, current_user
from sqlalchemy.exc import IntegrityError
from app.extensions import db
from app.models.centro import Centro
from app.models.devolucion import Devolucion
from app.models.devolucion_folio import DevolucionFolio
from app.models.tipo_certificado import TipoCertificado
from app.devoluciones.forms import DevolucionForm, DevolucionEditForm, ImportarDevolucionForm
from app.services import import_excel
from app.services import movimientos as mov
from app.services.audit import log_audit
from app.services.mensajes import REFRESQUE_INTENTE
from app.services.queries import anio_solicitado, anios_con_folios, get_or_404
from app.utils import plural, parsear_fecha, quiere_json
from app.decorators import permiso_requerido

devoluciones_bp = Blueprint('devoluciones', __name__, url_prefix='/devoluciones')

HEADERS_FOLIOS = ['folio', 'tipoCert', 'anioCert', 'fecha', 'centro',
                  import_excel.COLUMNA_USUARIO]
MAX_PREVIA_MOSTRAR = 200


@devoluciones_bp.route('/')
@login_required
def index():
    """Una fila por devolución (encabezado); clic → detalle con sus folios."""
    # parsear_fecha acepta dd/mm/aaaa (lo que envía flatpickr) o ISO;
    # inválido → None: el filtro se ignora y la lista queda completa.
    busqueda = request.args.get('busqueda', '').strip()[:50]
    centro_id = request.args.get('centroId', type=int)
    desde = parsear_fecha(request.args.get('desde', ''))
    hasta = parsear_fecha(request.args.get('hasta', ''))
    # Sin año explícito rige el año en curso, aunque haya búsqueda o fechas.
    anio = anio_solicitado()
    pagination, cantidades = mov.pagina_encabezados(
        DevolucionFolio, busqueda=busqueda, centro_id=centro_id, anio=anio,
        desde=desde, hasta=hasta, page=request.args.get('page', 1, type=int))
    centros = Centro.query.filter_by(activo=True).order_by(Centro.name).all()
    return render_template('devoluciones/index.html', devoluciones=pagination.items,
                           cantidades=cantidades,
                           pagination=pagination, centros=centros,
                           current_busqueda=busqueda, current_centro=centro_id,
                           current_desde=desde, current_hasta=hasta,
                           anios=anios_con_folios(), current_anio=anio)


@devoluciones_bp.route('/<int:id>')
@login_required
def detalle(id):
    devolucion = get_or_404(Devolucion, id)
    registros = mov.registros_de(DevolucionFolio, id)
    return render_template('devoluciones/detalle.html', devolucion=devolucion,
                           registros=registros,
                           rangos=mov.rangos([r.folio for r in registros]))


@devoluciones_bp.route('/create', methods=['GET', 'POST'])
@login_required
@permiso_requerido('devoluciones.gestionar', hacia='blueprint')
def create():

    form = DevolucionForm()
    # choices solo para los ids enviados y solo del centro elegido: la lista
    # completa del centro podía cargar miles de filas en cada validación.
    centro_seleccionado = form.centroId.data if request.method == 'POST' else None
    seleccionados = request.form.getlist('folio_ids', type=int) if request.method == 'POST' else []
    form.folio_ids.choices = mov.choices_folios_devolucion(seleccionados, centro_seleccionado)
    form.centroId.choices = mov.choices_centros(
        None, placeholder='Seleccione el centro de salud')

    if form.validate_on_submit():
        foliosSeleccionados = form.folio_ids.data
        if not foliosSeleccionados:
            flash('Seleccione al menos un folio.', 'danger')
            return redirect(url_for('devoluciones.create'))
        posteriores = mov.entregados_despues_de(foliosSeleccionados, form.fechaDevolucion.data)
        if posteriores:
            numeros = sorted(posteriores.values())
            muestra = ', '.join(str(n) for n in numeros[:5]) + (' …' if len(numeros) > 5 else '')
            flash(f'{mov.MSG_DEVOLUCION_ANTES_ENTREGA} (folios {muestra}).', 'danger')
            return redirect(url_for('devoluciones.create'))

        try:
            if form.en_blanco.data:
                count, omitidos = mov.liberar_en_blanco(
                    folio_ids=foliosSeleccionados,
                    fecha=form.fechaDevolucion.data,
                    actor=current_user,
                    log_audit=log_audit,
                )
            else:
                count, omitidos = mov.crear_movimiento(
                    modelo=DevolucionFolio,
                    folio_ids=foliosSeleccionados,
                    fecha=form.fechaDevolucion.data,
                    centro_id=form.centroId.data,
                    user=current_user,
                    log_audit=log_audit,
                    **mov.REGISTRO[DevolucionFolio],
                )
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash('Registro duplicado: el folio ya tiene una devolución registrada por otra '
                  'operación. ' + REFRESQUE_INTENTE, 'danger')
            return redirect(url_for('devoluciones.create'))

        if form.en_blanco.data:
            if omitidos:
                flash(
                    f'{count} {plural(count, "folio")} {plural(count, "devuelto")} '
                    f'{plural(count, "vacío")} y disponible{"s" if count != 1 else ""} para reasignar; '
                    f'{omitidos} {plural(omitidos, "folio")} {plural(omitidos, "omitido")} '
                    'porque ya no estaban entregados. Refresque la lista.',
                    'warning',
                )
            else:
                flash(
                    f'{count} {plural(count, "folio")} {plural(count, "devuelto")} '
                    f'{plural(count, "vacío")} y disponible{"s" if count != 1 else ""} para reasignar a '
                    'otro centro de salud.',
                    'success',
                )
        else:
            flash(*mov.aviso_registro(DevolucionFolio, int(count > 0), count, omitidos))
        return redirect(url_for('devoluciones.index'))

    tipos = TipoCertificado.query.filter_by(activo=True) \
        .order_by(TipoCertificado.name).all()
    return render_template('devoluciones/create.html', form=form, tipos=tipos,
                           anios=anios_con_folios(), anio_defecto=date.today().year)


@devoluciones_bp.route('/<int:id>/api/folios')
@login_required
@permiso_requerido('devoluciones.gestionar', hacia='blueprint')
def api_folios_edicion(id):
    """Editor de folios de la devolución: los que puede tener (suyos +
    pendientes de su centro) y los del tipo/año ya en otra devolución."""
    devolucion = get_or_404(Devolucion, id)
    libres, ocupados = mov.candidatos_edicion(
        DevolucionFolio, devolucion, request.args.get('tipo', type=int),
        request.args.get('anio', type=int))
    return jsonify(libres=libres, ocupados=ocupados)


@devoluciones_bp.route('/<int:id>/edit', methods=['GET', 'POST'])
@login_required
@permiso_requerido('devoluciones.gestionar', hacia='blueprint')
def edit(id):
    """Edita la devolución completa: la fecha de TODOS sus folios y, si el form
    trae `editar_folios`, sus rangos (solo folios pendientes de su centro). El
    centro no se edita: una devolución queda siempre en el centro de la entrega."""
    devolucion = get_or_404(Devolucion, id)
    registros = mov.registros_de(DevolucionFolio, id)
    form = DevolucionEditForm()
    edita_folios = request.method == 'POST' and request.form.get('editar_folios') == '1'

    def pagina():
        return render_template('devoluciones/edit.html', form=form, devolucion=devolucion,
                               registros=registros, **mov.contexto_editor(registros))

    def respuesta_error(error):
        if quiere_json():
            return jsonify(ok=False, error=error), 400
        flash(error, 'danger')
        return pagina()

    if request.method == 'GET':
        form.fechaDevolucion.data = devolucion.fecha
        if quiere_json():
            return jsonify(ok=True, campos_html=render_template(
                'devoluciones/_form.html', form=form, devolucion=devolucion,
                registros=registros))

    if form.validate_on_submit():
        try:
            agregados, quitados = mov.editar_encabezado(
                DevolucionFolio, devolucion, fecha=form.fechaDevolucion.data,
                folio_ids=request.form.getlist('folio_ids', type=int) if edita_folios else None,
                rangos_pedidos=mov.leer_rangos(request.form.get('rangos')) if edita_folios else (),
                actor=current_user, log_audit=log_audit)
            db.session.commit()
        except mov.ErrorEdicion as e:
            db.session.rollback()
            return respuesta_error(str(e))
        except IntegrityError:
            db.session.rollback()
            return respuesta_error('Conflicto de concurrencia al actualizar la devolución. '
                                   'Refresque la lista e intente de nuevo.')

        if quiere_json():
            return jsonify(ok=True)
        flash('Devolución actualizada exitosamente'
              + mov.resumen_cambios(agregados, quitados, 'entregado') + '.', 'success')
        return redirect(url_for('devoluciones.detalle', id=devolucion.id))

    if quiere_json():
        return jsonify(ok=False, errores={k: v[0]
                                         for k, v in form.errors.items()}), 400
    return pagina()


@devoluciones_bp.route('/<int:id>/anular', methods=['POST'])
@login_required
@permiso_requerido('devoluciones.anular', hacia='blueprint')
def anular(id):
    """Deshace una devolución completa registrada por error (todos sus rangos);
    sus folios vuelven a 'entregado' (siguen en poder del centro). Todo o nada
    (mov.anular)."""
    devolucion = get_or_404(Devolucion, id)
    try:
        count = mov.anular(DevolucionFolio, devolucion, actor=current_user, log_audit=log_audit)
        db.session.commit()
    except mov.ErrorEdicion as e:
        db.session.rollback()
        flash(str(e), 'danger')
        return redirect(url_for('devoluciones.detalle', id=id))
    flash(f'Devolución #{id} anulada: {count} '
          f'{plural(count, "folio vuelve a estar entregado", "folios vuelven a estar entregados")}.',
          'success')
    return redirect(url_for('devoluciones.index'))

@devoluciones_bp.route('/api/folios/<int:centro_id>')
@login_required
def folios_por_centro(centro_id):
    tipo_id = request.args.get('tipo', type=int)
    return jsonify(mov.folios_entregados_a(centro_id, tipo_id))


@devoluciones_bp.route('/plantilla')
@login_required
@permiso_requerido('devoluciones.importar')
def plantilla():
    tipo = TipoCertificado.query.filter_by(activo=True) \
        .order_by(TipoCertificado.name).first()
    centro = Centro.query.filter_by(activo=True).order_by(Centro.name).first()
    ejemplo = [1000, tipo.name if tipo else 'Tipo de certificado', 2026,
               date.today().strftime('%d/%m/%Y'),
               centro.name if centro else 'Nombre del centro',
               current_user.username]
    return import_excel.respuesta_plantilla(
        'plantilla_devoluciones.xlsx', HEADERS_FOLIOS, ejemplo)


@devoluciones_bp.route('/importar', methods=['GET', 'POST'])
@login_required
@permiso_requerido('devoluciones.importar')
def importar():

    form = ImportarDevolucionForm()

    if form.validate_on_submit():
        try:
            filas = import_excel.leer_filas(
                form.archivo.data, HEADERS_FOLIOS,
                import_excel.MAX_FOLIOS_POR_ARCHIVO)
        except import_excel.ImportExcelError as e:
            flash(str(e), 'danger')
            return render_template('devoluciones/importar.html', form=form)

        preview, payload = mov.resolver_folios_para_importar(
            filas, estado='entregado')
        total_validos = sum(1 for p in preview if p['error'] is None)
        if not total_validos:
            flash('Ningún folio del archivo es válido para devolución.', 'danger')
        centros_nombre = ', '.join(sorted(
            {p['centro'] for p in preview if p['error'] is None and p['centro']}))
        return render_template(
            'devoluciones/importar.html', form=form, preview=preview,
            payload_json=json.dumps(payload), total_validas=total_validos,
            max_mostrar=MAX_PREVIA_MOSTRAR,
            centros_nombre=centros_nombre,
        )
    return render_template('devoluciones/importar.html', form=form)


@devoluciones_bp.route('/importar/confirmar', methods=['POST'])
@login_required
@permiso_requerido('devoluciones.importar')
def importar_confirmar():

    items, error = import_excel.parsear_confirmacion(request.form.get('payload'))
    if error:
        flash(error, 'danger')
        return redirect(url_for('devoluciones.importar'))

    try:
        encabezados, count, omitidos = mov.registrar_importacion(
            DevolucionFolio, items, actor=current_user, log_audit=log_audit)
        db.session.commit()
    except mov.ErrorImportacion as e:  # rechaza antes de escribir nada
        flash(str(e), e.categoria)
        return redirect(url_for('devoluciones.importar'))
    except IntegrityError:
        db.session.rollback()
        flash('Registro duplicado: el folio ya tiene una devolución registrada por otra '
              'operación. ' + REFRESQUE_INTENTE, 'danger')
        return redirect(url_for('devoluciones.index'))

    flash(*mov.aviso_registro(DevolucionFolio, encabezados, count, omitidos))
    return redirect(url_for('devoluciones.index'))
