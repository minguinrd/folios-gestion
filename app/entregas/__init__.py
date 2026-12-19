import json
from datetime import date

from flask import Blueprint, render_template, redirect, url_for, flash, request, jsonify
from flask_login import login_required, current_user
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload
from app.extensions import db
from app.models.centro import Centro
from app.models.entrega import Entrega
from app.models.entrega_folio import EntregaFolio
from app.models.folio import ESTADOS_ENTREGABLES, Folio
from app.models.tipo_certificado import TipoCertificado
from app.entregas.forms import EntregaCreateForm, EntregaEditForm, ImportarEntregaForm
from app.services import import_excel
from app.services import movimientos as mov
from app.services.audit import log_audit
from app.services.mensajes import REFRESQUE_INTENTE
from app.services.queries import (anio_solicitado, anios_con_folios, get_or_404, numero_contiene,
                                  usuario_activo)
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
    # limit solo lo manda el create (sin búsqueda pide el total del tipo);
    # sin el parámetro se mantiene el tope de 100 que usa editar entrega.
    limit = min(max(request.args.get('limit', 100, type=int), 1), mov.MAX_FOLIOS_SELECT)
    folios, total = mov.folios_disponibles(q, tipo_id, limit, anio)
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
    form.folio_ids.choices = mov.choices_folios_entrega(seleccionados)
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
                fecha_field='fechaEntrega',
                folio_ids=foliosSeleccionados,
                fecha=form.fechaEntrega.data,
                centro_id=form.centroId.data,
                user=current_user,
                estado_origen=ESTADOS_ENTREGABLES,
                estado_destino='entregado',
                excluir_nulos=True,
                tabla_audit='entrega_folios',
                log_audit=log_audit,
                extra={'recibidoPor': form.recibidoPor.data},
            )
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash('Registro duplicado: el folio ya tiene una entrega registrada por otra '
                  'operación. ' + REFRESQUE_INTENTE, 'danger')
            return redirect(url_for('entregas.create'))

        if omitidos:
            flash(
                f'{count} {plural(count, "entrega")} {plural(count, "registrada")}; '
                f'{omitidos} {plural(omitidos, "folio")} {plural(omitidos, "omitido")} '
                'porque ya no estaban disponibles. Refresque la lista.',
                'warning',
            )
        else:
            flash(
                f'{count} {plural(count, "entrega")} {plural(count, "registrada")} exitosamente.',
                'success',
            )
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

    # El centro viene por fila en el payload (el hidden es editable):
    # revalida cada centro contra la DB antes de cualquier registro.
    cids = {cid for _, _, _, cid in items}
    centros = {c.id: c for c in Centro.query.filter(Centro.id.in_(cids)).all()}
    if any(cid not in centros or not centros[cid].activo for cid in cids):
        flash('Centro de salud inválido.', 'danger')
        return redirect(url_for('entregas.importar'))

    # Revalida contra la DB: el estado pudo cambiar desde la vista previa.
    # choices_folios_entrega solo devuelve los que siguen disponibles.
    # Duplicado en el payload: gana la última fila (igual que antes).
    mapa = {}
    for fid, uid, fecha, cid in items:
        mapa[fid] = (uid, fecha, cid)
    ids_validos = [fid for fid, _ in mov.choices_folios_entrega(list(mapa))]
    if not ids_validos:
        flash('Ningún folio sigue disponible para entrega.', 'warning')
        return redirect(url_for('entregas.importar'))

    # Atribución, fecha y centro por folio (el Excel manda por fila): un
    # crear_movimiento por (centro, responsable, fecha) — centros o fechas
    # distintas en un mismo archivo respetan su fila. uid inválido/inexistente
    # → fallback al actor (usuario_activo); audit siempre queda en el actor.
    grupos = {}
    for fid in ids_validos:
        uid, fecha, cid = mapa[fid]
        grupos.setdefault((cid, uid, fecha), []).append(fid)

    try:
        count = 0
        omitidos = 0
        for (cid, uid, fecha), fids in grupos.items():
            parcial, omitidos_parcial = mov.crear_movimiento(
                modelo=EntregaFolio,
                fecha_field='fechaEntrega',
                folio_ids=fids,
                fecha=fecha,
                centro_id=cid,
                user=usuario_activo(uid, current_user),
                actor=current_user,
                estado_origen=ESTADOS_ENTREGABLES,
                estado_destino='entregado',
                excluir_nulos=True,
                tabla_audit='entrega_folios',
                log_audit=log_audit,
            )
            count += parcial
            omitidos += omitidos_parcial
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        flash('Registro duplicado: el folio ya tiene una entrega registrada por otra '
              'operación. ' + REFRESQUE_INTENTE, 'danger')
        return redirect(url_for('entregas.index'))

    if omitidos:
        flash(
            f'{count} {plural(count, "entrega")} {plural(count, "registrada")}; '
            f'{omitidos} {plural(omitidos, "folio")} {plural(omitidos, "omitido")} '
            'porque ya no estaban disponibles. Refresque la lista.',
            'warning',
        )
    else:
        flash(
            f'{count} {plural(count, "entrega")} {plural(count, "registrada")} exitosamente.',
            'success',
        )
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
    datos_anteriores = entrega.to_dict() | {'rangos': mov.rangos([r.folio for r in registros])}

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
        folio_ids = request.form.getlist('folio_ids', type=int) if edita_folios \
            else [r.folio_id for r in registros]
        # Las reglas del encabezado miran los folios que quedan en la entrega.
        quedan = [r for r in registros if r.folio_id in set(folio_ids)]
        devoluciones = [r.folio.devolucion for r in quedan if r.folio.devolucion]
        cambia_centro = form.centroId.data != entrega.centroId
        # Con folios ya devueltos, re-apuntar el centro haría divergir para
        # siempre Reportes y Devoluciones; uno transferido ya tiene otro centro.
        if cambia_centro and devoluciones:
            return respuesta_error('Hay folios de esta entrega ya devueltos: '
                                   'no puede cambiarse el centro.')
        if cambia_centro and any(r.centroId != entrega.centroId for r in quedan):
            return respuesta_error('Hay folios de esta entrega transferidos a otro '
                                   'centro: no puede cambiarse el centro.')
        if devoluciones and form.fechaEntrega.data > min(d.fechaDevolucion for d in devoluciones):
            return respuesta_error('La fecha de entrega no puede ser posterior a una '
                                   'devolución registrada de sus folios.')
        try:
            entrega.fecha = form.fechaEntrega.data
            entrega.centroId = form.centroId.data
            entrega.recibidoPor = form.recibidoPor.data
            for r in registros:
                r.fechaEntrega = entrega.fecha
                r.recibidoPor = entrega.recibidoPor
                if cambia_centro:
                    r.centroId = entrega.centroId
            agregados, quitados = mov.editar_folios(
                modelo=EntregaFolio, encabezado=entrega, folio_ids=folio_ids,
                actor=current_user, log_audit=log_audit,
                rangos=mov.leer_rangos(request.form.get('rangos'))) if edita_folios else (0, 0)
            db.session.flush()
            final = mov.registros_de(EntregaFolio, id)
            log_audit(current_user.id, 'UPDATE', 'entregas', entrega.id, datos_anteriores,
                      {**entrega.to_dict(), 'folios': len(final),
                       'rangos': mov.rangos([r.folio for r in final]),
                       'agregados': agregados, 'quitados': quitados})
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
