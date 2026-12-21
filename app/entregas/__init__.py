from datetime import date

from flask import Blueprint, render_template, redirect, url_for, flash, request, jsonify, make_response
from flask_login import login_required, current_user
from sqlalchemy.exc import IntegrityError
from app.extensions import db
from app.models.centro import Centro
from app.models.entrega import Entrega
from app.models.entrega_folio import EntregaFolio
from app.models.memo import Memo
from app.models.tipo_certificado import TipoCertificado
from app.entregas.forms import EntregaCreateForm, EntregaEditForm
from app.services import memos as memos_svc
from app.services import movimientos as mov
from app.services.audit import log_audit
from app.services.mensajes import REFRESQUE_INTENTE
from app.services.queries import anio_solicitado, anios_con_folios, get_or_404
from app.utils import plural, parsear_fecha, quiere_json
from app.decorators import permiso_requerido


entregas_bp = Blueprint('entregas', __name__, url_prefix='/entregas')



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


def _tras_registrar(count, omitidos, entrega):
    """Aviso del registro y, si se creó la entrega, a su detalle: allí está su
    conduce (el aviso lo ofrece). Sin entrega, al listado."""
    mensaje, categoria = mov.aviso_registro(EntregaFolio, int(count > 0), count, omitidos)
    if entrega is None:
        flash(mensaje, categoria)
        return redirect(url_for('entregas.index'))
    flash(f'{mensaje} Imprima el conduce de entrega con el botón «Conduce de entrega».', categoria)
    return redirect(url_for('entregas.detalle', id=entrega.id))


@entregas_bp.route('/<int:id>/conduce')
@login_required
def conduce(id):
    """Conduce de entrega en PDF (modelo de Conduces/templates): sus rangos,
    el centro que recibe, quién entregó y quién recibió."""
    from weasyprint import HTML
    from app.entregas.memos import imagen_pdf

    entrega = get_or_404(Entrega, id)
    renglones = mov.rangos([r.folio for r in mov.registros_de(EntregaFolio, id)])
    tipos_entrega = {r['tipo_id'] for r in renglones}
    tipos = TipoCertificado.query.filter(
        (TipoCertificado.activo.is_(True)) | (TipoCertificado.id.in_(tipos_entrega))
    ).order_by(TipoCertificado.name).all()
    html = render_template('entregas/conduce_pdf.html', entrega=entrega, renglones=renglones,
                           tipos=tipos, tipos_entrega=tipos_entrega,
                           escudo=imagen_pdf('escudo_salud_publica.png'))
    response = make_response(HTML(string=html).write_pdf())
    response.headers['Content-Type'] = 'application/pdf'
    response.headers['Content-Disposition'] = f'inline; filename=conduce-entrega-{entrega.id}.pdf'
    return response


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
    pendientes = memos_svc.pendientes_de_entrega()
    form.memoId.choices = [('', 'Sin memorándum (folios de 2026 y anteriores)')] + [
        (m['id'], f"{m['numero']} · {m['centro']} · {len(m['folios'])} folios") for m in pendientes]
    # choices solo en POST y solo para los folios enviados (validación):
    # en GET el select se llena vía JS contra /api/folios-disponibles.
    # Con memo, los folios salen del memo (svc.entregar), no de esta lista.
    seleccionados = request.form.getlist('folio_ids', type=int) if request.method == 'POST' else []
    memo_id = request.form.get('memoId', type=int)
    form.folio_ids.choices = ([(i, str(i)) for i in seleccionados] if memo_id
                              else mov.choices_folios_entrega(seleccionados))
    form.centroId.choices = mov.choices_centros(
        None, placeholder='Seleccione el centro de salud')

    if form.validate_on_submit() and form.memoId.data:
        memo = get_or_404(Memo, form.memoId.data)
        try:
            count, omitidos = memos_svc.entregar(memo, fecha=form.fechaEntrega.data,
                                                 recibido_por=form.recibidoPor.data,
                                                 actor=current_user, log_audit=log_audit)
            db.session.commit()
        except memos_svc.ErrorMemo as e:
            db.session.rollback()
            flash(str(e), 'danger')
            return redirect(url_for('entregas.create'))
        except IntegrityError:
            db.session.rollback()
            flash('Registro duplicado: algún folio del memo ya tiene una entrega registrada '
                  'por otra operación. ' + REFRESQUE_INTENTE, 'danger')
            return redirect(url_for('entregas.create'))
        return _tras_registrar(count, omitidos, Entrega.query.filter_by(memoId=memo.id).first())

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

        registro = EntregaFolio.query.filter(
            EntregaFolio.folio_id.in_(foliosSeleccionados)).first() if count else None
        return _tras_registrar(count, omitidos, registro and registro.encabezado)

    tipos = TipoCertificado.query.filter_by(activo=True) \
        .order_by(TipoCertificado.name).all()
    return render_template('entregas/create.html', form=form, tipos=tipos,
                           anios=anios_con_folios(), memos_pendientes=pendientes,
                           anio_defecto=date.today().year)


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
