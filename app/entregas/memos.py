"""Memorándums de entrega (/entregas/memos): listado, detalle, PDF, importar
el Excel de reservados de Bioestadística y anular. Viven en el blueprint de
entregas para no sumar un ítem al menú lateral (ya está al límite)."""

import json
from datetime import date

from flask import flash, make_response, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func

from app.decorators import permiso_requerido
from app.entregas import entregas_bp
from app.entregas.forms import ImportarEntregaForm
from app.extensions import db
from app.models.centro import Centro
from app.models.folio import Folio
from app.models.memo import Memo
from app.services import import_excel
from app.services import memos as svc
from app.services.audit import log_audit
from app.services.movimientos import rangos
from app.services.pdf import logo_pdf
from app.services.queries import get_or_404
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
    return render_template('entregas/memo_detalle.html', memo=memo, total=len(folios),
                           por_estado=por_estado)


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
                           logo=logo_pdf())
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
