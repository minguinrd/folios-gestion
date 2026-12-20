import json
from datetime import date

from flask import Blueprint, abort, render_template, request, jsonify, flash, redirect, send_file, url_for
from flask_login import login_required, current_user
from sqlalchemy.orm import selectinload
from app.decorators import permiso_requerido
from app.extensions import db
from app.folios.forms import ComentarioFolioForm, ImportarFolioForm, TransferirFolioForm
from app.models.centro import Centro
from app.models.entrega_folio import EntregaFolio
from app.models.folio import ESTADOS_ENTREGABLES, Folio
from app.models.folio_comentario import FolioComentario
from app.models.tipo_certificado import TipoCertificado
from app.models.transferencia_folio import TransferenciaFolio
from app.models.devolucion_vacia import DevolucionVacia
from app.reportes import respuesta_excel, respuesta_pdf
from app.services import import_excel
from app.services.audit import log_audit
from app.services.emparejar_folios import resolver_filas
from app.services.escaneos import archivo_escaneo, validar_carpeta
from app.services.movimientos import choices_centros
from app.services.permisos import puede
from app.services.queries import anio_solicitado, anios_con_folios, get_or_404, numero_contiene
from app.utils import plural, quiere_json

folios_bp = Blueprint('folios', __name__, url_prefix='/folios')

HEADERS_FOLIO = ['folio']
# Opcionales (plantilla nueva): acotan un número que se repite entre año/tipo.
HEADERS_FOLIO_OPCIONALES = ['anio', 'tipo']
MAX_PREVIA_MOSTRAR = 200


def _valor_si_no(valor):
    return valor if valor in ('si', 'no') else None


def _filtrar_folios(query):
    """Aplica los filtros del listado (?anioCert, tipoCert, centroId, estado,
    digitado, escaneado, busqueda) y los devuelve; el listado y sus exports comparten
    esta función para que un export traiga exactamente lo que se ve."""
    tipo = request.args.get('tipoCert', type=int)
    centro = request.args.get('centroId', type=int)
    estado = request.args.get('estado')
    busqueda = request.args.get('busqueda', '').strip()[:50]
    # Sin año explícito rige el año en curso, también al buscar por número.
    anio = anio_solicitado()
    # Banderas independientes del estado ('si'/'no'; otro valor = sin filtrar).
    # 'no' incluye NULL: la columna es nullable.
    digitado = _valor_si_no(request.args.get('digitado'))
    escaneado = _valor_si_no(request.args.get('escaneado'))

    if anio:
        query = query.filter_by(anioCert=anio)
    if tipo:
        query = query.filter_by(tipoCert_id=tipo)
    if centro:
        # Folios entregados a ese centro (misma regla que Reportes).
        query = query.join(EntregaFolio, Folio.entrega).filter(EntregaFolio.centroId == centro)
    if estado:
        # Columnas explícitas: tras el join de centroId, filter_by apuntaría a EntregaFolio.
        if estado == 'nulo':
            query = query.filter(Folio.nulo.is_(True))
        else:
            # «Disponible» incluye los devueltos vacíos (igual que los KPIs).
            query = query.filter(Folio.estado.in_(
                ESTADOS_ENTREGABLES if estado == 'disponible' else (estado,)),
                Folio.nulo.is_(False))
    for columna, valor in ((Folio.digitado, digitado), (Folio.escaneado, escaneado)):
        if valor == 'si':
            query = query.filter(columna.is_(True))
        elif valor == 'no':
            query = query.filter(columna.is_not(True))
    if busqueda:
        query = query.filter(numero_contiene(Folio.folio, busqueda))
    return query, dict(anio=anio, tipo=tipo, centro=centro, estado=estado, busqueda=busqueda,
                       digitado=digitado, escaneado=escaneado)


@folios_bp.route('/export/excel')
@login_required
def export_excel():
    query, filtros = _filtrar_folios(Folio.query)
    return respuesta_excel(query, filtros['anio'])


@folios_bp.route('/export/pdf')
@login_required
def export_pdf():
    query, filtros = _filtrar_folios(Folio.query)
    volver = url_for('folios.index', **{k: v for k, v in request.args.items()
                                  # anioCert vacío = «Todos»: no es lo mismo que ausente.
                                  if v or k == 'anioCert'})
    return respuesta_pdf(query, filtros['anio'], volver)


@folios_bp.route('/')
@login_required
def index():
    # tipo_cert se recorre fila a fila en la plantilla: sin esto son +25 queries/página
    query = Folio.query.options(selectinload(Folio.tipo_cert))

    query, filtros = _filtrar_folios(query)
    anio, tipo, centro, estado, busqueda, digitado, escaneado = (
        filtros[k] for k in ('anio', 'tipo', 'centro', 'estado', 'busqueda', 'digitado', 'escaneado'))

    page = request.args.get('page', 1, type=int)
    per_page = min(max(request.args.get('per_page', 25, type=int), 1), 200)
    # Folio.folio se repite entre año/tipo: sin Folio.id como desempate las
    # páginas se solapan y filas se repiten/saltan con LIMIT/OFFSET.
    pagination = query.order_by(Folio.folio, Folio.id).paginate(page=page, per_page=per_page, error_out=False)

    tipos = TipoCertificado.query.filter_by(activo=True).order_by(TipoCertificado.name).all()

    return render_template('folios/index.html',
        pagination=pagination,
        folios=pagination.items,
        tipos=tipos,
        centros=Centro.query.filter_by(activo=True).order_by(Centro.name).all(),
        anios=anios_con_folios(),
        current_anio=anio,
        current_tipo=tipo,
        current_centro=centro,
        current_estado=estado,
        current_digitado=digitado,
        current_escaneado=escaneado,
        current_busqueda=busqueda
    )


@folios_bp.route('/<int:id>')
@login_required
def details(id):
    folio = get_or_404(Folio, id)
    return render_template('folios/details.html', **_contexto_detalle(folio))


@folios_bp.route('/<int:id>/escaneo')
@login_required
def escaneo(id):
    """JPG escaneado del folio (miniatura del detalle y vista completa)."""
    ruta = archivo_escaneo(get_or_404(Folio, id))
    if ruta is None:
        abort(404)
    return send_file(ruta, mimetype='image/jpeg', conditional=True)


def _contexto_detalle(folio, form=None, form_transfer=None):
    """Datos del detalle: folio, form de comentario, form de transferencia y
    historiales (comentarios y transferencias, más recientes primero, con
    relaciones eager-loaded para evitar N+1)."""
    comentarios = (FolioComentario.query
                   .filter_by(folio_id=folio.id)
                   .options(selectinload(FolioComentario.usuario))
                   .order_by(FolioComentario.createAt.desc(),
                             FolioComentario.id.desc())
                   .all())
    transferencias = (TransferenciaFolio.query
                      .filter_by(folio_id=folio.id)
                      .options(selectinload(TransferenciaFolio.centro_origen),
                               selectinload(TransferenciaFolio.centro_destino),
                               selectinload(TransferenciaFolio.usuario))
                      .order_by(TransferenciaFolio.fecha.desc(),
                                TransferenciaFolio.id.desc())
                      .all())
    devoluciones_vacias = (DevolucionVacia.query
                           .filter_by(folio_id=folio.id)
                           .options(selectinload(DevolucionVacia.centro),
                                    selectinload(DevolucionVacia.entregado_por),
                                    selectinload(DevolucionVacia.usuario))
                           .order_by(DevolucionVacia.fechaDevolucion.desc(),
                                     DevolucionVacia.id.desc())
                           .all())
    if form_transfer is None:
        form_transfer = TransferirFolioForm()
    if folio.entrega:
        form_transfer.centroDestino.choices = _choices_destino(folio.entrega.centroId)
    return {
        'folio': folio,
        'form': form or ComentarioFolioForm(),
        'form_transfer': form_transfer,
        'comentarios': comentarios,
        'transferencias': transferencias,
        'devoluciones_vacias': devoluciones_vacias,
        'hay_escaneo': folio.escaneado and archivo_escaneo(folio) is not None,
    }


def _choices_destino(actual_id):
    """Centros activos para el destino, sin el centro actual del folio."""
    return [(cid, nombre) for cid, nombre
            in choices_centros(None, placeholder='Seleccione el centro destino…')
            if cid and cid != actual_id]


@folios_bp.route('/<int:id>/comentarios', methods=['POST'])
@login_required
def crear_comentario(id):
    """Cualquier rol autenticado puede anotar: es trazabilidad, no edición."""
    folio = get_or_404(Folio, id)
    form = ComentarioFolioForm()
    if not form.validate_on_submit():
        # Re-render del detalle con el error del campo (vacío / >1000).
        return render_template('folios/details.html',
                               **_contexto_detalle(folio, form))

    comentario = FolioComentario(
        folio_id=folio.id,
        user_id=current_user.id,
        texto=form.texto.data.strip(),
    )
    db.session.add(comentario)
    db.session.flush()
    log_audit(current_user.id, 'INSERT', 'folio_comentarios', comentario.id,
              None, {'texto': comentario.texto})
    db.session.commit()
    flash('Comentario añadido.', 'success')
    return redirect(url_for('folios.details', id=folio.id) + '#comentarios')


@folios_bp.route('/comentarios/<int:cid>/editar', methods=['POST'])
@login_required
def editar_comentario(cid):
    comentario = get_or_404(FolioComentario, cid)
    ancla = url_for('folios.details', id=comentario.folio_id) + '#comentarios'

    if comentario.user_id != current_user.id:
        flash('No tiene permisos para esta acción.', 'danger')
        return redirect(ancla)

    form = ComentarioFolioForm()
    if not form.validate_on_submit():
        flash('El comentario no puede estar vacío ni superar 1000 caracteres.',
              'danger')
        return redirect(ancla)

    old = {'texto': comentario.texto}
    comentario.texto = form.texto.data.strip()
    log_audit(current_user.id, 'UPDATE', 'folio_comentarios', comentario.id,
              old, {'texto': comentario.texto})
    db.session.commit()
    flash('Comentario actualizado.', 'success')
    return redirect(ancla)


@folios_bp.route('/comentarios/<int:cid>/borrar', methods=['POST'])
@login_required
def borrar_comentario(cid):
    comentario = get_or_404(FolioComentario, cid)
    ancla = url_for('folios.details', id=comentario.folio_id) + '#comentarios'

    if comentario.user_id != current_user.id and not current_user.is_admin():
        flash('No tiene permisos para esta acción.', 'danger')
        return redirect(ancla)

    old = {'texto': comentario.texto}
    db.session.delete(comentario)
    log_audit(current_user.id, 'DELETE', 'folio_comentarios', cid, old, None)
    db.session.commit()
    flash('Comentario eliminado.', 'success')
    return redirect(ancla)


@folios_bp.route('/validar-escaneados', methods=['POST'])
@login_required
@permiso_requerido('escaneos.subir', hacia='blueprint')
def validar_escaneados():
    """Reconcilia scans/ contra la DB (marca y desmarca folios escaneados).

    `volver=escaneos` (botón «Reescanear carpetas» del módulo Escaneos) deja al
    usuario en esa pantalla; cualquier otro valor vuelve a Folios.
    """
    reporte = validar_carpeta(current_user.id)
    destino = (url_for('escaneos.subir') if request.form.get('volver') == 'escaneos'
               else url_for('folios.index'))

    if reporte['error_raiz']:
        flash('No existe la carpeta de escaneados: nada fue validado.',
              'danger')
        return redirect(destino)

    m, d = reporte['marcados'], reporte['desmarcados']
    partes = [f'{m} {plural(m, "folio")} {plural(m, "marcado")}',
              f'{d} {plural(d, "folio")} {plural(d, "desmarcado")}']
    if reporte['ignorados']:
        i = reporte['ignorados']
        partes.append(f'{i} {plural(i, "archivo")} {plural(i, "ignorado")}')
    flash('Validación completada: ' + ', '.join(partes) + '.', 'success')
    if reporte['ambiguos']:
        n = reporte['ambiguos']
        flash(f'{n} {plural(n, "archivo")} con formato anterior '
              '(<año>/<número>.jpg) coinciden con varios tipos y no se '
              'aplicaron. Muévalos a <año>/<id del tipo>/ (ver '
              'migrar_escaneos.py).', 'warning')
    if reporte['anios_sin_carpeta']:
        anios = ', '.join(str(a) for a in reporte['anios_sin_carpeta'])
        flash(f'Sin carpeta para {anios}: esos folios no se desmarcaron.',
              'warning')
    return redirect(destino)


@folios_bp.route('/update-status', methods=['POST'])
@login_required
def update_status():
    if not puede('folios.actualizar'):
        return jsonify({'success': False, 'message': 'No tiene permisos.'}), 403

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'success': False, 'message': 'Cuerpo JSON inválido.'}), 400

    folio_ids = data.get('folio_ids')
    if not isinstance(folio_ids, list) or not folio_ids:
        return jsonify({'success': False, 'message': 'Se requiere una lista de folios.'}), 400
    if not all(isinstance(i, int) and not isinstance(i, bool) for i in folio_ids):
        return jsonify({'success': False, 'message': "El campo 'folio_ids' debe ser una lista de enteros."}), 400
    if len(folio_ids) > 1000:
        return jsonify({'success': False, 'message': 'Máximo 1000 folios por operación.'}), 400

    # Solo se tocan las banderas enviadas: reenviar la otra desde una página
    # vieja pisaba lo que otro usuario marcó entretanto (Digitado deshacía un Nulo).
    # 'escaneado' no se edita a mano: lo marcan la subida de escaneos y
    # «Validar Escaneados» contra la carpeta (si llega en el cuerpo, se ignora).
    flags = {}
    for key in ('digitado', 'nulo'):
        if key not in data:
            continue
        if not isinstance(data[key], bool):
            return jsonify({'success': False, 'message': f"El campo '{key}' debe ser verdadero o falso."}), 400
        flags[key] = data[key]
    if not flags:
        return jsonify({'success': False, 'message': "Indique 'digitado' o 'nulo'."}), 400

    # Comentario opcional (el diálogo de «Nulo» lo pide): queda en el detalle del folio.
    comentario = data.get('comentario', '')
    if not isinstance(comentario, str) or len(comentario.strip()) > 1000:
        return jsonify({'success': False, 'message': 'El comentario debe ser texto de hasta 1000 caracteres.'}), 400
    comentario = comentario.strip()

    folios = Folio.query.filter(Folio.id.in_(folio_ids)).all()
    updated = 0
    for folio in folios:
        old = {k: getattr(folio, k) for k in flags}
        for k, v in flags.items():
            setattr(folio, k, v)
        log_audit(current_user.id, 'UPDATE', 'folios', folio.id, old, flags)
        if comentario:
            nota = FolioComentario(folio_id=folio.id, user_id=current_user.id, texto=comentario)
            db.session.add(nota)
            db.session.flush()
            log_audit(current_user.id, 'INSERT', 'folio_comentarios', nota.id, None, {'texto': comentario})
        updated += 1

    db.session.commit()
    return jsonify({
        'success': True,
        'message': f'{updated} {plural(updated, "folio")} {plural(updated, "actualizado")}.',
    })



# --- Marcar Digitados en lote (botón del listado) ---
# Elegibles: devueltos, no nulos y sin digitar. El tope coincide con update-status.
MAX_MARCAR_DIGITADOS = 1000


def _devueltos_sin_digitar():
    return Folio.query.filter(Folio.estado == 'devuelto', Folio.nulo.is_not(True),
                              Folio.digitado.is_not(True))


@folios_bp.route('/api/devueltos-sin-digitar')
@login_required
def api_devueltos_sin_digitar():
    """Folios elegibles para el modal, filtrados por centro (de la entrega),
    tipo y año (misma regla de año que el listado)."""
    if not puede('folios.actualizar'):
        return jsonify({'error': 'No tiene permisos.'}), 403
    query = _devueltos_sin_digitar().options(selectinload(Folio.tipo_cert))
    centro = request.args.get('centroId', type=int)
    tipo = request.args.get('tipoCert', type=int)
    anio = anio_solicitado()
    if centro:
        query = query.join(EntregaFolio, Folio.entrega).filter(EntregaFolio.centroId == centro)
    if tipo:
        query = query.filter(Folio.tipoCert_id == tipo)
    if anio:
        query = query.filter(Folio.anioCert == anio)
    folios = (query.order_by(Folio.tipoCert_id, Folio.anioCert, Folio.folio)
              .limit(MAX_MARCAR_DIGITADOS + 1).all())
    return jsonify({
        'folios': [{'id': f.id, 'folio': f.folio, 'anio': f.anioCert, 'tipo': f.tipo_cert.name}
                   for f in folios[:MAX_MARCAR_DIGITADOS]],
        'truncado': len(folios) > MAX_MARCAR_DIGITADOS,
    })


@folios_bp.route('/marcar-digitados', methods=['POST'])
@login_required
def marcar_digitados():
    """Marca digitado los folios elegidos que sigan elegibles (otro usuario
    pudo marcarlos o anularlos mientras el modal estaba abierto)."""
    if not puede('folios.actualizar'):
        return jsonify({'success': False, 'message': 'No tiene permisos.'}), 403
    data = request.get_json(silent=True)
    ids = data.get('folio_ids') if isinstance(data, dict) else None
    if (not isinstance(ids, list) or not ids or len(ids) > MAX_MARCAR_DIGITADOS
            or not all(isinstance(i, int) and not isinstance(i, bool) for i in ids)):
        return jsonify({'success': False, 'message':
                        f'Envíe entre 1 y {MAX_MARCAR_DIGITADOS} folios.'}), 400
    folios = _devueltos_sin_digitar().filter(Folio.id.in_(ids)).all()
    for folio in folios:
        log_audit(current_user.id, 'UPDATE', 'folios', folio.id,
                  {'digitado': folio.digitado}, {'digitado': True})
        folio.digitado = True
    db.session.commit()
    n = len(folios)
    mensaje = f'{n} {plural(n, "folio")} {plural(n, "marcado")} como {plural(n, "digitado")}.'
    if n < len(ids):
        mensaje += f' {len(ids) - n} ya no estaban pendientes.'
    return jsonify({'success': True, 'message': mensaje})

# --- estado 'perdido' (marcaje reversible, solo desde el detalle) ---

ESTADOS_MARCABLES_PERDIDO = ('disponible', 'entregado')


def _destino_de_recuperacion(folio):
    """Estado previo DERIVADO del registro de entrega: con EntregaFolio →
    entregado; sin registro → disponible."""
    return 'entregado' if folio.entrega is not None else 'disponible'


def _cambiar_estado(folio, destino):
    """Transición del estado del folio con auditoría (el llamador valida)."""
    old = {'estado': folio.estado}
    folio.estado = destino
    log_audit(current_user.id, 'UPDATE', 'folios', folio.id, old,
              {'estado': destino})


@folios_bp.route('/<int:id>/perder', methods=['POST'])
@permiso_requerido('folios.perder', hacia='blueprint')
def perder(id):
    folio = get_or_404(Folio, id)
    if folio.estado not in ESTADOS_MARCABLES_PERDIDO:
        flash('Solo se pueden marcar como perdidos folios disponibles '
              'o entregados.', 'danger')
        return redirect(url_for('folios.details', id=folio.id))
    _cambiar_estado(folio, 'perdido')
    db.session.commit()
    flash('Folio marcado como perdido.', 'success')
    return redirect(url_for('folios.details', id=folio.id))


@folios_bp.route('/<int:id>/recuperar', methods=['POST'])
@permiso_requerido('folios.perder', hacia='blueprint')
def recuperar(id):
    folio = get_or_404(Folio, id)
    if folio.estado != 'perdido':
        flash('Solo los folios perdidos se pueden recuperar.', 'danger')
        return redirect(url_for('folios.details', id=folio.id))
    _cambiar_estado(folio, _destino_de_recuperacion(folio))
    db.session.commit()
    flash('Folio recuperado.', 'success')
    return redirect(url_for('folios.details', id=folio.id))


# --- corrección manual de estado (sin entrega/devolución que lo justifique) ---

ESTADOS_CORREGIBLES = ('disponible', 'entregado', 'devuelto')


@folios_bp.route('/<int:id>/estado', methods=['GET', 'POST'])
@permiso_requerido('folios.actualizar', hacia='blueprint')
def cambiar_estado(id):
    """Corrige a mano el estado del folio (auditado; 'perdido' no entra:

    su marcaje y recuperación son un flujo propio con reglas derivadas del
    registro de entrega)."""
    folio = get_or_404(Folio, id)
    if request.method == 'GET':
        # Panel de inspecciones (JSON): campos del form. Sin JSON no hay
        # form que mostrar en GET → de vuelta al detalle.
        if quiere_json():
            return jsonify(ok=True, campos_html=render_template(
                'folios/_form_estado.html', folio=folio))
        return redirect(url_for('folios.details', id=folio.id))
    nuevo = request.form.get('estado', '').strip()
    if folio.estado == 'reservado':
        # Su memo manda: liberarlo a mano dejaría el memo con un folio fantasma.
        error = 'El folio está reservado en un memorándum: anule el memo para liberarlo.'
        if quiere_json():
            return jsonify(ok=False, error=error), 400
        flash(error, 'danger')
        return redirect(url_for('folios.details', id=folio.id))
    if nuevo not in ESTADOS_CORREGIBLES:
        if quiere_json():
            return jsonify(ok=False, error='Estado inválido.'), 400
        flash('Estado inválido.', 'danger')
        return redirect(url_for('folios.details', id=folio.id))
    if nuevo == folio.estado:
        if quiere_json():
            return jsonify(ok=False,
                           error='Ese ya es el estado del folio.'), 400
        flash('Ese ya es el estado del folio.', 'info')
        return redirect(url_for('folios.details', id=folio.id))
    _cambiar_estado(folio, nuevo)
    db.session.commit()
    aviso = _contradiccion_con_registros(folio)
    if quiere_json():
        return jsonify(ok=True, **({'aviso': aviso} if aviso else {}))
    flash('Estado actualizado exitosamente.', 'success')
    if aviso:
        flash(aviso, 'warning')
    return redirect(url_for('folios.details', id=folio.id))


def _contradiccion_con_registros(folio):
    """Aviso si el estado no lo respalda su registro de entrega/devolución.

    Misma regla y textos que Inspecciones (estado_inconsistente): la corrección
    manual se permite, pero quien la hace sabe que el folio aparecerá allí.
    """
    if folio.estado == 'entregado' and folio.entrega is None:
        detalle = "Estado 'entregado' sin registro de entrega"
    elif folio.estado == 'devuelto' and folio.devolucion is None:
        detalle = "Estado 'devuelto' sin registro de devolución"
    elif folio.estado == 'disponible' and folio.entrega is not None:
        detalle = "Estado 'disponible' con entrega registrada"
    else:
        return None
    return detalle + ': el folio aparecerá en Inspecciones como inconsistente.'


# --- transferencia entre centros de salud ---

@folios_bp.route('/<int:id>/transferir', methods=['POST'])
@permiso_requerido('folios.transferir', hacia='blueprint')
def transferir(id):
    """Pasa un folio entregado de un centro a otro, con motivo obligatorio.

    Cambia el centro de la EntregaFolio activa y deja registro inmutable en
    transferencia_folios + audit (UPDATE entrega_folios, INSERT transferencia).
    """
    folio = get_or_404(Folio, id)
    if folio.estado != 'entregado' or folio.entrega is None:
        flash('Solo se pueden transferir folios entregados.', 'danger')
        return redirect(url_for('folios.details', id=folio.id))

    form = TransferirFolioForm()
    form.centroDestino.choices = _choices_destino(folio.entrega.centroId)
    if not form.validate_on_submit():
        # Re-render del detalle con los errores (destino inválido / sin motivo).
        return render_template('folios/details.html',
                               **_contexto_detalle(folio, form_transfer=form))

    centro_origen = folio.entrega.centroId
    centro_destino = form.centroDestino.data
    old = {'centroId': centro_origen}
    folio.entrega.centroId = centro_destino
    registro = TransferenciaFolio(
        folio_id=folio.id,
        centroOrigenId=centro_origen,
        centroDestinoId=centro_destino,
        userId=current_user.id,
        motivo=form.motivo.data.strip(),
    )
    db.session.add(registro)
    db.session.flush()
    log_audit(current_user.id, 'UPDATE', 'entrega_folios', folio.entrega.id,
              old, {'centroId': centro_destino})
    log_audit(current_user.id, 'INSERT', 'transferencia_folios', registro.id,
              None, registro.to_dict())
    db.session.commit()
    flash('Folio transferido exitosamente.', 'success')
    return redirect(url_for('folios.details', id=folio.id))


@folios_bp.route('/transferencias')
@login_required
def transferencias():
    """Seguimiento global de transferencias (paginado, con filtros)."""
    query = TransferenciaFolio.query.options(
        selectinload(TransferenciaFolio.folio),
        selectinload(TransferenciaFolio.centro_origen),
        selectinload(TransferenciaFolio.centro_destino),
        selectinload(TransferenciaFolio.usuario),
    )

    origen = request.args.get('origen', type=int)
    destino = request.args.get('destino', type=int)
    busqueda = request.args.get('busqueda', '').strip()[:50]

    if origen:
        query = query.filter(TransferenciaFolio.centroOrigenId == origen)
    if destino:
        query = query.filter(TransferenciaFolio.centroDestinoId == destino)
    if busqueda:
        query = (query.join(Folio, Folio.id == TransferenciaFolio.folio_id)
                    .filter(numero_contiene(Folio.folio, busqueda)))

    page = request.args.get('page', 1, type=int)
    per_page = min(max(request.args.get('per_page', 25, type=int), 1), 200)
    pagination = query.order_by(TransferenciaFolio.fecha.desc(),
                                TransferenciaFolio.id.desc()) \
                      .paginate(page=page, per_page=per_page, error_out=False)

    centros = Centro.query.order_by(Centro.name).all()
    return render_template('folios/transferencias.html',
        pagination=pagination,
        transferencias=pagination.items,
        centros=centros,
        current_origen=origen,
        current_destino=destino,
        current_busqueda=busqueda,
    )


def _preview_flag(filas, attr):
    """Filas del Excel → (preview, payload) para la bandera booleana `attr`.

    El emparejamiento (año/tipo opcionales, ambiguos, repetidos) vive en
    `resolver_filas`; el payload lleva los ids exactos.
    """
    preview = []
    payload = []
    for r in resolver_filas(filas):
        item = {'n': r['n'], 'folio': r['folio'], 'anio': r['anio'], 'tipo': r['tipo'],
                'encontrados': r.get('encontrados', 0), 'ya_marcado': 0,
                'a_actualizar': 0, 'error': r['error']}
        folio = r['obj']
        if folio is not None:
            item['ya_marcado'] = 1 if getattr(folio, attr) else 0
            item['a_actualizar'] = 1 - item['ya_marcado']
            payload.append(folio.id)
        preview.append(item)
    return preview, payload


def _preview_digitado(filas):
    """Filas del Excel → (preview, payload) para marcar digitado."""
    return _preview_flag(filas, 'digitado')


def _parsear_payload(payload_raw):
    """Hidden payload → conjunto de ids de folio únicos, o None si es inválido."""
    try:
        datos = json.loads(payload_raw or '')
    except (TypeError, ValueError):
        return None
    if not isinstance(datos, list) or not datos \
            or len(datos) > import_excel.MAX_FOLIOS_POR_ARCHIVO:
        return None
    ids = set()
    for valor in datos:
        if not isinstance(valor, int) or isinstance(valor, bool) or valor <= 0:
            return None
        ids.add(valor)
    return ids


def _leer_import_folios(archivo):
    return import_excel.leer_filas(
        archivo, HEADERS_FOLIO, import_excel.MAX_FOLIOS_POR_ARCHIVO,
        opcionales=HEADERS_FOLIO_OPCIONALES)


@folios_bp.route('/plantilla')
@login_required
@permiso_requerido('folios.importar')
def plantilla():
    tipo = TipoCertificado.query.filter_by(activo=True) \
        .order_by(TipoCertificado.name).first()
    return import_excel.respuesta_plantilla(
        'plantilla_folios.xlsx', HEADERS_FOLIO + HEADERS_FOLIO_OPCIONALES,
        [1000, date.today().year, tipo.name if tipo else ''])


@folios_bp.route('/importar', methods=['GET', 'POST'])
@login_required
@permiso_requerido('folios.importar')
def importar():
    form = ImportarFolioForm()
    if form.validate_on_submit():
        try:
            filas = _leer_import_folios(form.archivo.data)
        except import_excel.ImportExcelError as e:
            flash(str(e), 'danger')
            return render_template('folios/importar.html', form=form)

        preview, payload = _preview_digitado(filas)
        total_validos = sum(1 for p in preview if p['error'] is None)
        if not total_validos:
            flash('Ningún folio del archivo coincide con la base de datos.',
                  'danger')
        return render_template(
            'folios/importar.html', form=form, preview=preview,
            payload_json=json.dumps(payload), total_validas=total_validos,
            max_mostrar=MAX_PREVIA_MOSTRAR,
        )
    return render_template('folios/importar.html', form=form)


@folios_bp.route('/importar/confirmar', methods=['POST'])
@login_required
@permiso_requerido('folios.importar')
def importar_confirmar():
    ids = _parsear_payload(request.form.get('payload'))
    if ids is None:
        flash('Datos de importación inválidos. Repita la operación.', 'danger')
        return redirect(url_for('folios.importar'))

    # Revalida contra la DB: el hidden es editable y los folios pudieron
    # cambiar desde la vista previa (ids inexistentes se ignoran).
    actualizados = 0
    for folio in Folio.query.filter(Folio.id.in_(ids)).all():
        if folio.digitado:
            continue
        old = {'digitado': folio.digitado}
        folio.digitado = True
        log_audit(current_user.id, 'UPDATE', 'folios', folio.id, old,
                  {'digitado': True})
        actualizados += 1

    db.session.commit()
    if actualizados:
        flash(f'{actualizados} {plural(actualizados, "folio")} '
              f'{plural(actualizados, "marcado")} como digitado.', 'success')
    else:
        flash('Ningún folio nuevo por marcar: todos ya estaban digitados.',
              'warning')
    return redirect(url_for('folios.index'))


@folios_bp.route('/importar-nulos', methods=['GET', 'POST'])
@login_required
@permiso_requerido('folios.importar')
def importar_nulos():
    """Mismo flujo que importar(), pero marca la bandera `nulo`."""
    form = ImportarFolioForm()
    if form.validate_on_submit():
        try:
            filas = _leer_import_folios(form.archivo.data)
        except import_excel.ImportExcelError as e:
            flash(str(e), 'danger')
            return render_template('folios/importar.html', form=form,
                                   modo='nulo')

        preview, payload = _preview_flag(filas, 'nulo')
        total_validos = sum(1 for p in preview if p['error'] is None)
        if not total_validos:
            flash('Ningún folio del archivo coincide con la base de datos.',
                  'danger')
        return render_template(
            'folios/importar.html', form=form, preview=preview,
            payload_json=json.dumps(payload), total_validas=total_validos,
            max_mostrar=MAX_PREVIA_MOSTRAR, modo='nulo',
        )
    return render_template('folios/importar.html', form=form, modo='nulo')


@folios_bp.route('/importar-nulos/confirmar', methods=['POST'])
@login_required
@permiso_requerido('folios.importar')
def importar_nulos_confirmar():
    ids = _parsear_payload(request.form.get('payload'))
    if ids is None:
        flash('Datos de importación inválidos. Repita la operación.', 'danger')
        return redirect(url_for('folios.importar_nulos'))

    # Revalida contra la DB: el hidden es editable y los folios pudieron
    # cambiar desde la vista previa (ids inexistentes se ignoran).
    actualizados = 0
    for folio in Folio.query.filter(Folio.id.in_(ids)).all():
        if folio.nulo:
            continue
        old = {'nulo': folio.nulo}
        folio.nulo = True
        log_audit(current_user.id, 'UPDATE', 'folios', folio.id, old,
                  {'nulo': True})
        actualizados += 1

    db.session.commit()
    if actualizados:
        flash(f'{actualizados} {plural(actualizados, "folio")} '
              f'{plural(actualizados, "marcado")} como nulo.', 'success')
    else:
        flash('Ningún folio nuevo por marcar: todos ya estaban nulos.',
              'warning')
    return redirect(url_for('folios.index'))
