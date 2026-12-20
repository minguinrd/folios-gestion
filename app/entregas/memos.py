"""Memorándums de entrega (/entregas/memos): listado, detalle, PDF, importar
el Excel de reservados de Bioestadística y anular. Viven en el blueprint de
entregas para no sumar un ítem al menú lateral (ya está al límite)."""

import json
import os
from base64 import b64encode
from datetime import date

from flask import current_app, flash, jsonify, make_response, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from app.decorators import permiso_requerido
from app.entregas import entregas_bp
from app.entregas.forms import EntregaMemoForm, ImportarEntregaForm, MemoCreateForm
from app.extensions import db
from app.models.centro import Centro
from app.models.entrega_folio import EntregaFolio
from app.models.folio import Folio
from app.models.memo import Memo
from app.models.tipo_certificado import TipoCertificado
from app.services import import_excel
from app.services import memos as svc
from app.services.audit import log_audit
from app.services import movimientos as mov
from app.services.movimientos import choices_centros, rangos
from app.services.permisos import puede
from app.services.queries import anios_con_folios, get_or_404
from app.utils import plural

MAX_PREVIA_MOSTRAR = 200


def _conteos(memo_ids):
    """{memo_id: {estado: cantidad}} de los folios de cada memo."""
    if not memo_ids:
        return {}
    salida = {}
    for mid, estado, n in db.session.query(Folio.memoId, Folio.estado, func.count()) \
            .filter(Folio.memoId.in_(memo_ids)).group_by(Folio.memoId, Folio.estado):
        salida.setdefault(mid, {})[estado] = n
    return salida


@entregas_bp.route('/memos')
@login_required
def memos():
    numero = request.args.get('numero', '').strip().upper()[:20]
    centro_id = request.args.get('centroId', type=int)
    estado = request.args.get('estado', '')
    query = Memo.query
    if numero:
        query = query.filter(Memo.numero.contains(numero))
    if centro_id:
        query = query.filter(Memo.centroId == centro_id)
    if estado == 'vigente':
        query = query.filter(Memo.anulado.is_(False))
    elif estado == 'anulado':
        query = query.filter(Memo.anulado.is_(True))
    pagination = query.order_by(Memo.anio.desc(), Memo.secuencia.desc()) \
        .paginate(page=request.args.get('page', 1, type=int), per_page=25, error_out=False)
    centros = Centro.query.filter_by(activo=True).order_by(Centro.name).all()
    return render_template('entregas/memos.html', memos=pagination.items,
                           pagination=pagination, centros=centros,
                           conteos=_conteos([m.id for m in pagination.items]),
                           current_numero=numero, current_centro=centro_id,
                           current_estado=estado)


@entregas_bp.route('/memos/nuevo', methods=['GET', 'POST'])
@login_required
@permiso_requerido('memos.crear', hacia='blueprint')
def memo_nuevo():
    """Hace un memorándum en la app: centro + fecha + renglones de folios
    disponibles; el número (PREFIJO-AAAA-NNNN) lo asigna la app al guardar."""
    form = MemoCreateForm()
    # La validación real de cada folio la hace svc.crear (todo o nada).
    seleccionados = request.form.getlist('folio_ids', type=int) if request.method == 'POST' else []
    form.folio_ids.choices = [(i, str(i)) for i in seleccionados]
    form.centroId.choices = choices_centros(None, placeholder='Seleccione el centro de salud')
    if request.method == 'GET':
        form.fecha.data = date.today()
    if form.validate_on_submit():
        try:
            memo = svc.crear(centro_id=form.centroId.data, fecha=form.fecha.data,
                             folio_ids=form.folio_ids.data, actor=current_user,
                             log_audit=log_audit)
            db.session.commit()
        except svc.ErrorMemo as e:
            db.session.rollback()
            flash(str(e), 'danger')
        except IntegrityError:
            # Otro memo tomó el mismo número en el mismo instante.
            db.session.rollback()
            flash('Otro memorándum se creó al mismo tiempo. Intente de nuevo.', 'danger')
        else:
            n = len(set(form.folio_ids.data))
            flash(f'Memorándum {memo.numero} creado: {n} '
                  f'{plural(n, "folio reservado", "folios reservados")} para {memo.centro.name}.',
                  'success')
            return redirect(url_for('entregas.memo_detalle', id=memo.id))
    tipos = TipoCertificado.query.filter_by(activo=True).order_by(TipoCertificado.name).all()
    proximo, _ = svc.siguiente_numero(date.today().year)
    return render_template('entregas/memo_nuevo.html', form=form, tipos=tipos,
                           anios=anios_con_folios(), anio_defecto=date.today().year,
                           proximo=proximo)


@entregas_bp.route('/memos/api/reservables')
@login_required
@permiso_requerido('memos.crear', hacia='blueprint')
def memos_reservables():
    return jsonify(svc.folios_reservables(request.args.get('tipo', type=int),
                                          request.args.get('anio', type=int),
                                          request.args.get('memo', type=int)))


@entregas_bp.route('/memos/<int:id>/editar', methods=['GET', 'POST'])
@login_required
@permiso_requerido('memos.crear', hacia='blueprint')
def memo_editar(id):
    """Agrega o quita folios del memo (y su fecha). Si ya se entregó, su
    entrega cambia igual: los folios de la entrega son siempre los del memo."""
    memo = get_or_404(Memo, id)
    entrega = svc.entrega_del_memo(memo)
    if memo.anulado or (entrega and not puede('entregas.gestionar')):
        flash(f'El memo {memo.numero} está anulado.' if memo.anulado else
              'El memo ya se entregó: cambiar sus folios cambia la entrega y requiere '
              'permiso para gestionar entregas.', 'danger')
        return redirect(url_for('entregas.memo_detalle', id=id))
    actuales = svc.folios_del_memo(memo)
    form = MemoCreateForm()
    form.submit.label.text = 'Guardar cambios'
    seleccionados = (request.form.getlist('folio_ids', type=int) if request.method == 'POST'
                     else [f.id for f in actuales])
    form.folio_ids.choices = [(i, str(i)) for i in seleccionados]
    form.centroId.choices = [(memo.centroId, memo.centro.name)]
    if request.method == 'GET':
        form.fecha.data, form.centroId.data = memo.fecha, memo.centroId
        form.folio_ids.data = seleccionados
    if form.validate_on_submit():
        try:
            agregados, quitados = svc.editar(memo, folio_ids=form.folio_ids.data,
                                             fecha=form.fecha.data, actor=current_user,
                                             log_audit=log_audit)
            db.session.commit()
        except svc.ErrorMemo as e:
            db.session.rollback()
            flash(str(e), 'danger')
        else:
            cambios = mov.resumen_cambios(agregados, quitados, 'disponible')
            flash(f'Memorándum {memo.numero} actualizado{cambios}'
                  f'{" (su entrega se ajustó igual)" if entrega and (agregados or quitados) else ""}.',
                  'success')
            return redirect(url_for('entregas.memo_detalle', id=id))
    filas = [{'tipo': r['tipo_id'], 'anio': r['anio'], 'desde': r['desde'], 'hasta': r['hasta']}
             for r in rangos(actuales)]
    tipos = TipoCertificado.query.filter_by(activo=True).order_by(TipoCertificado.name).all()
    return render_template('entregas/memo_nuevo.html', form=form, tipos=tipos, memo=memo,
                           entrega=entrega, filas=filas, anios=anios_con_folios(),
                           anio_defecto=filas[0]['anio'] if filas else date.today().year,
                           proximo=memo.numero)


def _datos_memo(memo):
    folios = Folio.query.filter_by(memoId=memo.id).all()
    por_estado = {}
    for f in folios:
        por_estado.setdefault(f.estado, []).append(f)
    return folios, {e: rangos(fs) for e, fs in por_estado.items()}


@entregas_bp.route('/memos/<int:id>')
@login_required
def memo_detalle(id):
    memo = get_or_404(Memo, id)
    folios, por_estado = _datos_memo(memo)
    form = EntregaMemoForm()
    if not form.is_submitted():
        form.fechaEntrega.data = date.today()
    return render_template('entregas/memo_detalle.html', memo=memo, total=len(folios),
                           entrega=svc.entrega_del_memo(memo),
                           por_estado=por_estado, form_entrega=form)


@entregas_bp.route('/memos/<int:id>/entregar', methods=['POST'])
@login_required
@permiso_requerido('entregas.gestionar', hacia='blueprint')
def memo_entregar(id):
    """Registra la entrega de TODOS los folios reservados del memo a su centro:
    la única forma de entregar un reservado (una entrega por memo; después,
    sus folios cambian editando el memo)."""
    memo = get_or_404(Memo, id)
    form = EntregaMemoForm()
    if not form.validate_on_submit():
        for errores in form.errors.values():
            flash(errores[0], 'danger')
        return redirect(url_for('entregas.memo_detalle', id=id))
    if memo.anulado:
        flash(f'El memo {memo.numero} está anulado.', 'danger')
        return redirect(url_for('entregas.memo_detalle', id=id))
    if svc.entrega_del_memo(memo):
        flash(f'El memo {memo.numero} ya se entregó: para cambiar sus folios, edite el memo.',
              'warning')
        return redirect(url_for('entregas.memo_detalle', id=id))
    ids = [f.id for f in Folio.query.filter_by(memoId=memo.id, estado='reservado')
           .with_for_update()]
    if not ids:
        flash('El memo no tiene folios reservados por entregar.', 'warning')
        return redirect(url_for('entregas.memo_detalle', id=id))
    try:
        creados, omitidos = mov.crear_movimiento(
            modelo=EntregaFolio, folio_ids=ids, fecha=form.fechaEntrega.data,
            centro_id=memo.centroId, user=current_user, log_audit=log_audit,
            extra={'recibidoPor': form.recibidoPor.data}, memo=memo,
            **mov.REGISTRO[EntregaFolio])
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        flash('Registro duplicado: algún folio ya tiene una entrega registrada por otra '
              'operación. Refresque e intente de nuevo.', 'danger')
        return redirect(url_for('entregas.memo_detalle', id=id))
    flash(*mov.aviso_registro(EntregaFolio, int(creados > 0), creados, omitidos))
    return redirect(url_for('entregas.memo_detalle', id=id))


def _escudo():
    """Escudo del modelo de memorándum como data-URI (WeasyPrint sin red ni disco)."""
    ruta = os.path.join(current_app.static_folder, 'img', 'escudo_salud_publica.png')
    with open(ruta, 'rb') as f:
        return 'data:image/png;base64,' + b64encode(f.read()).decode('ascii')


@entregas_bp.route('/memos/<int:id>/pdf')
@login_required
def memo_pdf(id):
    """Memorándum de entrega (modelo de memorandums/templates): un renglón por
    tramo consecutivo de tipo/año. Los devueltos en blanco no salen."""
    from weasyprint import HTML

    memo = get_or_404(Memo, id)
    folios = [f for f in Folio.query.filter_by(memoId=memo.id)
              if f.estado != 'devuelto_vacio']
    html = render_template('entregas/memo_pdf.html', memo=memo, renglones=rangos(folios),
                           escudo=_escudo())
    response = make_response(HTML(string=html).write_pdf())
    response.headers['Content-Type'] = 'application/pdf'
    response.headers['Content-Disposition'] = f'inline; filename={memo.numero}.pdf'
    return response


@entregas_bp.route('/memos/<int:id>/anular', methods=['POST'])
@login_required
@permiso_requerido('memos.anular')
def memo_anular(id):
    memo = get_or_404(Memo, id)
    try:
        n = svc.anular(memo, actor=current_user, log_audit=log_audit)
        db.session.commit()
    except svc.ErrorMemo as e:
        db.session.rollback()
        flash(str(e), 'danger')
        return redirect(url_for('entregas.memo_detalle', id=id))
    flash(f'Memo {memo.numero} anulado: {n} '
          f'{plural(n, "folio vuelve a estar disponible", "folios vuelven a estar disponibles")}.',
          'success')
    return redirect(url_for('entregas.memo_detalle', id=id))


@entregas_bp.route('/memos/plantilla')
@login_required
@permiso_requerido('memos.importar')
def memos_plantilla():
    centro = Centro.query.filter_by(activo=True).order_by(Centro.name).first()
    ejemplo = [f'DPSS1-{date.today().year}-0001', 1000, 'DEFUNCIONES', date.today().year,
               date.today().strftime('%d/%m/%Y'),
               centro.name if centro else 'Nombre del centro', 'reservado',
               current_user.username]
    return import_excel.respuesta_plantilla(
        'plantilla_reservados.xlsx', svc.HEADERS_RESERVADOS, ejemplo)


@entregas_bp.route('/memos/importar', methods=['GET', 'POST'])
@login_required
@permiso_requerido('memos.importar')
def memos_importar():
    form = ImportarEntregaForm()
    if form.validate_on_submit():
        try:
            filas = import_excel.leer_filas(form.archivo.data, svc.HEADERS_RESERVADOS,
                                            import_excel.MAX_FOLIOS_POR_ARCHIVO)
        except import_excel.ImportExcelError as e:
            flash(str(e), 'danger')
            return render_template('entregas/memos_importar.html', form=form)
        preview, payload = svc.resolver_reservados(filas)
        if not payload:
            flash('Ningún folio del archivo se puede reservar.', 'danger')
        return render_template(
            'entregas/memos_importar.html', form=form, preview=preview,
            payload_json=json.dumps(payload), total_validas=len(payload),
            memos_archivo=sorted({p['memo'] for p in preview if p['error'] is None}),
            max_mostrar=MAX_PREVIA_MOSTRAR)
    return render_template('entregas/memos_importar.html', form=form)


@entregas_bp.route('/memos/importar/confirmar', methods=['POST'])
@login_required
@permiso_requerido('memos.importar')
def memos_importar_confirmar():
    try:
        grupos = svc.parsear_payload(request.form.get('payload'))
        n_memos, reservados, omitidos = svc.reservar(
            grupos, actor=current_user, log_audit=log_audit)
        db.session.commit()
    except svc.ErrorMemo as e:
        db.session.rollback()
        flash(str(e), 'danger')
        return redirect(url_for('entregas.memos_importar'))
    msg = (f'{reservados} {plural(reservados, "folio reservado", "folios reservados")} en '
           f'{n_memos} {plural(n_memos, "memo")}')
    if omitidos:
        flash(f'{msg}; {omitidos} {plural(omitidos, "folio omitido", "folios omitidos")} '
              'porque cambiaron de estado desde la vista previa.', 'warning')
    else:
        flash(msg + '.', 'success')
    return redirect(url_for('entregas.memos'))
