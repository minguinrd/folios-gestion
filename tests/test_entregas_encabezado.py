"""Entregas y devoluciones por encabezado: una fila del listado por envío,
con detalle de sus folios (en rangos) y edición que abarca todos sus folios."""
from datetime import date

from app.extensions import db
from app.models.audit_log import AuditLog
from app.models.centro import Centro
from app.models.devolucion import Devolucion
from app.models.devolucion_folio import DevolucionFolio
from app.models.entrega import Entrega
from app.models.entrega_folio import EntregaFolio
from app.services.backup import crear_backup, restaurar_backup
from tests.conftest import make_folio


def _entregar(client, centro, folios, fecha='2026-09-01', recibido='Ana Pérez'):
    return client.post('/entregas/create', data={
        'centroId': centro.id, 'folio_ids': [f.id for f in folios],
        'fechaEntrega': fecha, 'recibidoPor': recibido,
    }, follow_redirects=True)


def _folios(tipo, *numeros):
    return [make_folio(tipo, anio=2026, numero=n) for n in numeros]


def test_un_envio_es_una_fila_con_sus_folios(auth_client, tipo, centro):
    folios = _folios(tipo, 100, 101, 102, 200)
    _entregar(auth_client, centro, folios)

    entrega = Entrega.query.one()
    assert {r.entregaId for r in EntregaFolio.query} == {entrega.id}

    html = auth_client.get('/entregas/?anioCert=').get_data(as_text=True)
    assert html.count('data-href="/entregas/') == 1
    assert f'data-href="/entregas/{entrega.id}"' in html
    assert '>4</span>' in html, 'la fila muestra la cantidad de folios'


def test_dos_envios_son_dos_filas(auth_client, tipo, centro):
    a, b = _folios(tipo, 300, 301)
    _entregar(auth_client, centro, [a])
    _entregar(auth_client, centro, [b])  # mismo día, centro y usuario: otra entrega
    assert Entrega.query.count() == 2


def test_detalle_muestra_rangos_sin_lista_de_folios(auth_client, tipo, centro):
    folios = _folios(tipo, 100, 101, 102, 200)
    _entregar(auth_client, centro, folios)
    entrega = Entrega.query.one()

    html = auth_client.get(f'/entregas/{entrega.id}').get_data(as_text=True)
    assert 'Entrega #' in html and centro.name in html and 'Ana Pérez' in html
    assert '<td>100</td><td>102</td><td class="text-end">3</td>' in html
    assert '<td>200</td><td>200</td><td class="text-end">1</td>' in html
    assert f'/folios/{folios[0].id}' not in html, 'sin lista folio por folio'


def test_editar_cambia_todos_los_folios(auth_client, tipo, centro):
    _entregar(auth_client, centro, _folios(tipo, 100, 101))
    entrega = Entrega.query.one()
    otro = Centro(name='Centro Dos', telefono='1', direccion='x', activo=True)
    db.session.add(otro)
    db.session.commit()

    resp = auth_client.post(f'/entregas/{entrega.id}/edit', data={
        'fechaEntrega': '2026-09-05', 'centroId': otro.id, 'recibidoPor': 'Luis',
    })
    assert resp.headers['Location'].endswith(f'/entregas/{entrega.id}')
    registros = EntregaFolio.query.all()
    assert {(r.fechaEntrega, r.centroId, r.recibidoPor) for r in registros} == {
        (date(2026, 9, 5), otro.id, 'Luis')}
    audit = AuditLog.query.filter_by(accion='UPDATE', tabla='entregas').one()
    assert audit.registro_id == entrega.id


def test_no_cambia_centro_con_un_folio_transferido(auth_client, tipo, centro):
    _entregar(auth_client, centro, _folios(tipo, 100, 101))
    entrega = Entrega.query.one()
    otro = Centro(name='Centro Dos', telefono='1', direccion='x', activo=True)
    db.session.add(otro)
    db.session.flush()
    EntregaFolio.query.first().centroId = otro.id  # como lo deja una transferencia
    db.session.commit()

    html = auth_client.post(f'/entregas/{entrega.id}/edit', data={
        'fechaEntrega': '2026-09-01', 'centroId': otro.id,
    }, follow_redirects=True).get_data(as_text=True)
    assert 'transferidos a otro centro' in html
    db.session.refresh(entrega)
    assert entrega.centroId == centro.id


def test_devolucion_es_una_fila_y_edita_la_fecha(auth_client, tipo, centro):
    folios = _folios(tipo, 100, 101)
    _entregar(auth_client, centro, folios)
    auth_client.post('/devoluciones/create', data={
        'centroId': centro.id, 'folio_ids': [f.id for f in folios],
        'fechaDevolucion': '2026-09-10'}, follow_redirects=True)
    dev = Devolucion.query.one()
    assert {r.devolucionId for r in DevolucionFolio.query} == {dev.id}

    html = auth_client.get('/devoluciones/?anioCert=').get_data(as_text=True)
    assert html.count('data-href="/devoluciones/') == 1

    auth_client.post(f'/devoluciones/{dev.id}/edit', data={'fechaDevolucion': '2026-09-12'})
    assert {r.fechaDevolucion for r in DevolucionFolio.query} == {date(2026, 9, 12)}


def test_devolver_en_blanco_toda_la_entrega_la_borra(auth_client, tipo, centro):
    folios = _folios(tipo, 100, 101)
    _entregar(auth_client, centro, folios)
    entrega_id = Entrega.query.one().id

    auth_client.post('/devoluciones/create', data={
        'centroId': centro.id, 'folio_ids': [folios[0].id],
        'fechaDevolucion': '2026-09-10', 'en_blanco': 'y'})
    assert db.session.get(Entrega, entrega_id) is not None, 'aún le queda un folio'

    auth_client.post('/devoluciones/create', data={
        'centroId': centro.id, 'folio_ids': [folios[1].id],
        'fechaDevolucion': '2026-09-10', 'en_blanco': 'y'})
    assert db.session.get(Entrega, entrega_id) is None
    assert AuditLog.query.filter_by(accion='DELETE', tabla='entregas').count() == 1


def test_restaurar_respaldo_sin_encabezados_los_reconstruye(app, tipo, centro, operador, admin):
    """Respaldo anterior a 0021: sin tablas de encabezado ni FK por folio."""
    a, b, c = (make_folio(tipo, anio=2026, numero=n, estado='entregado') for n in (1, 2, 3))
    for f, fecha in ((a, date(2026, 3, 1)), (b, date(2026, 3, 1)), (c, date(2026, 4, 1))):
        db.session.add(EntregaFolio(folio_id=f.id, fechaEntrega=fecha,
                                    centroId=centro.id, userId=operador.id))
    db.session.commit()
    respaldo = crear_backup()
    respaldo['datos'].pop('entregas')
    respaldo['datos'].pop('devoluciones')
    for fila in respaldo['datos']['entrega_folios']:
        fila.pop('entregaId')
    for nombre in ('entregas', 'devoluciones'):
        respaldo['meta']['esquema'].pop(nombre, None)
    respaldo['meta']['esquema']['entrega_folios'].remove('entregaId')
    respaldo['meta']['esquema']['devolucion_folios'].remove('devolucionId')

    restaurar_backup(respaldo)

    assert Entrega.query.count() == 2, 'un encabezado por fecha+centro+responsable'
    assert EntregaFolio.query.filter(EntregaFolio.entregaId.is_(None)).count() == 0
