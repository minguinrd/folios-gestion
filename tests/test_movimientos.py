"""Entregas/devoluciones: edición segura y lotes sin ids repetidos."""

from datetime import date

from app.extensions import db
from app.models.centro import Centro
from app.models.entrega_folio import EntregaFolio
from app.services.movimientos import crear_movimiento
from tests.conftest import make_folio, make_user


def test_crear_movimiento_ids_duplicados_sin_omitidos_falsos(app, tipo, centro):
    """folio_ids=[7,7]: el segundo encuentro ve el estado ya mutado y contaba
    un '1 folio omitido' inexistente en el flash."""
    folio = make_folio(tipo, anio=2026, numero=9001)
    user = make_user('ope_dup', 'operador')

    creados, omitidos = crear_movimiento(
        modelo=EntregaFolio, fecha_field='fechaEntrega',
        folio_ids=[folio.id, folio.id], fecha=date(2026, 9, 28),
        centro_id=centro.id, user=user,
        estado_origen='disponible', estado_destino='entregado',
        excluir_nulos=True, tabla_audit='entrega_folios',
        log_audit=lambda *a, **k: None,
    )
    assert creados == 1
    assert omitidos == 0, 'el id repetido no debe contar como omitido'


def test_edit_entrega_folio_devuelto_no_cambia_centro(
        auth_client, app, centro, folio_entregado):
    """El folio devuelto quedó en el centro de la devolución: re-apuntar la
    entrega a otro centro divergía Reportes y Devoluciones para siempre."""
    entrega = folio_entregado.entrega
    auth_client.post('/devoluciones/create', data={
        'centroId': centro.id, 'folio_ids': [folio_entregado.id],
        'fechaDevolucion': '2026-09-29',
    }, follow_redirects=True)

    otro = Centro(name='Otro Centro Edit', telefono='2', direccion='x',
                  activo=True)
    db.session.add(otro)
    db.session.commit()

    auth_client.post(f'/entregas/{entrega.id}/edit', data={
        'folio_id': folio_entregado.id, 'fechaEntrega': '2026-09-28',
        'centroId': otro.id,
    }, follow_redirects=True)

    db.session.refresh(entrega)
    assert entrega.centroId == centro.id, \
        'no debe cambiar el centro de una entrega ya devuelta'


def test_edit_entrega_fecha_posterior_a_devolucion_rechazada(
        auth_client, app, centro, folio_entregado):
    """fechaEntrega posterior a fechaDevolucion dejaba la línea de tiempo
    invertida en los reportes."""
    entrega = folio_entregado.entrega
    auth_client.post('/devoluciones/create', data={
        'centroId': centro.id, 'folio_ids': [folio_entregado.id],
        'fechaDevolucion': '2026-09-29',
    }, follow_redirects=True)

    resp = auth_client.post(f'/entregas/{entrega.id}/edit', data={
        'folio_id': folio_entregado.id, 'fechaEntrega': '2026-10-15',
        'centroId': centro.id,
    }, follow_redirects=True)

    db.session.refresh(entrega)
    assert entrega.fechaEntrega < date(2026, 10, 15), \
        'no debe guardar una entrega posterior a la devolución'


def test_api_disponibles_trae_numero_anio_y_tipo(auth_client, tipo):
    make_folio(tipo, anio=2026, numero=1001)
    db.session.commit()
    items = auth_client.get(f'/entregas/api/folios-disponibles?tipo={tipo.id}').get_json()
    item = next(i for i in items if i['texto'].startswith('Folio 1001'))
    assert (item['folio'], item['anio'], item['tipo']) == (1001, 2026, tipo.id)


def test_api_pendientes_del_centro_trae_numero_anio_y_tipo(auth_client, tipo, centro, operador):
    f = make_folio(tipo, anio=2026, numero=2002, estado='entregado')
    db.session.add(EntregaFolio(folio_id=f.id, fechaEntrega=date(2026, 1, 5),
                                centroId=centro.id, userId=operador.id))
    db.session.commit()
    items = auth_client.get(f'/devoluciones/api/folios/{centro.id}?tipo={tipo.id}').get_json()
    assert [(i['folio'], i['anio'], i['tipo'], i['tipo_nombre']) for i in items] == [
        (2002, 2026, tipo.id, tipo.name)]


def _devolver(client, centro, folio, fecha):
    return client.post('/devoluciones/create', data={
        'centroId': centro.id, 'folio_ids': [folio.id], 'fechaDevolucion': fecha,
    }, follow_redirects=True)


def test_devolucion_anterior_a_la_entrega_rechazada(auth_client, app, centro, folio_entregado):
    """La entrega es del 01/09/2026: devolver el 15/08 invertía la línea de tiempo
    (Inspecciones lo detectaba después como «devolución anterior a la entrega»)."""
    from app.models.devolucion_folio import DevolucionFolio
    resp = _devolver(auth_client, centro, folio_entregado, '2026-08-15')
    assert 'anterior a la entrega' in resp.get_data(as_text=True)
    assert DevolucionFolio.query.count() == 0
    db.session.refresh(folio_entregado)
    assert folio_entregado.estado == 'entregado'

    _devolver(auth_client, centro, folio_entregado, '2026-09-01')  # mismo día: válido
    assert DevolucionFolio.query.count() == 1


def test_edit_devolucion_no_cambia_centro_ni_fecha_anterior(auth_client, app, centro,
                                                            folio_entregado):
    """Editar la devolución dejaba re-apuntarla a otro centro o a una fecha previa
    a la entrega (editar la entrega ya lo impedía en sentido inverso)."""
    from app.models.devolucion_folio import DevolucionFolio
    _devolver(auth_client, centro, folio_entregado, '2026-09-10')
    dev = DevolucionFolio.query.one()
    otro = Centro(name='Otro Centro Dev', telefono='2', direccion='x', activo=True)
    db.session.add(otro)
    db.session.commit()

    # Editar es por encabezado y solo cambia la fecha: el centro enviado se ignora.
    resp = auth_client.post(f'/devoluciones/{dev.devolucionId}/edit', data={
        'fechaDevolucion': '2026-09-10', 'centroId': otro.id,
    }, follow_redirects=True)
    assert 'exitosamente' in resp.get_data(as_text=True)
    resp = auth_client.post(f'/devoluciones/{dev.devolucionId}/edit', data={
        'fechaDevolucion': '2026-08-20',
    }, follow_redirects=True)
    assert 'anterior a la entrega' in resp.get_data(as_text=True)

    db.session.refresh(dev)
    assert (dev.centroId, dev.fechaDevolucion) == (centro.id, date(2026, 9, 10))


def test_crear_movimiento_en_lote_audita_cada_registro_con_su_id(app, tipo, centro):
    """Con un solo flush para todo el lote, cada auditoría sigue apuntando a su registro."""
    folios = [make_folio(tipo, anio=2026, numero=n) for n in (9101, 9102, 9103)]
    nulo = make_folio(tipo, anio=2026, numero=9104, nulo=True)
    user = make_user('ope_lote', 'operador')
    auditados = []
    creados, omitidos = crear_movimiento(
        modelo=EntregaFolio, fecha_field='fechaEntrega',
        folio_ids=[f.id for f in folios] + [nulo.id, 999999], fecha=date(2026, 9, 28),
        centro_id=centro.id, user=user,
        estado_origen='disponible', estado_destino='entregado',
        excluir_nulos=True, tabla_audit='entrega_folios',
        log_audit=lambda *a, **k: auditados.append(a),
    )
    assert (creados, omitidos) == (3, 2)
    entregas = {e.id: e.folio_id for e in EntregaFolio.query.all()}
    assert sorted(entregas.values()) == sorted(f.id for f in folios)
    assert {a[3]: a[5]['folio_id'] for a in auditados if a[2] == 'entrega_folios'} == entregas
    # Un solo encabezado para el lote, auditado con su cantidad de folios.
    [encabezado] = [a for a in auditados if a[2] == 'entregas']
    assert encabezado[5]['folios'] == 3
    assert {e.entregaId for e in EntregaFolio.query} == {encabezado[3]}
    assert all(f.estado == 'entregado' for f in folios) and nulo.estado == 'disponible'
