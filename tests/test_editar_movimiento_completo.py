"""Editar la entrega/devolución completa: además del encabezado, agregar y
quitar folios. Un folio en otro encabezado (superposición) hace que no se
guarde nada y el error nombra los folios y sus centros."""
import json

from app.extensions import db
from app.models.devolucion import Devolucion
from app.models.devolucion_folio import DevolucionFolio
from app.models.entrega import Entrega
from app.models.entrega_folio import EntregaFolio
from app.models.folio import Folio
from tests.conftest import make_folio


def _folios(tipo, *numeros):
    folios = [make_folio(tipo, anio=2026, numero=n) for n in numeros]
    db.session.commit()
    return folios


def _entregar(client, centro, folios):
    client.post('/entregas/create', data={
        'centroId': centro.id, 'folio_ids': [f.id for f in folios],
        'fechaEntrega': '2026-09-01', 'recibidoPor': 'Ana'})
    return Entrega.query.order_by(Entrega.id.desc()).first()


def _editar_entrega(client, entrega, folios, **extra):
    return client.post(f'/entregas/{entrega.id}/edit', data={
        'fechaEntrega': '2026-09-01', 'centroId': entrega.centroId, 'recibidoPor': 'Ana',
        'editar_folios': '1', 'folio_ids': [f.id for f in folios], **extra},
        follow_redirects=True)


def _estado(folio):
    return db.session.get(Folio, folio.id).estado


def test_agrega_y_quita_folios_de_la_entrega(auth_client, tipo, centro):
    a, b, c = _folios(tipo, 100, 101, 102)
    entrega = _entregar(auth_client, centro, [a, b])

    html = _editar_entrega(auth_client, entrega, [b, c]).get_data(as_text=True)
    assert '1 folio agregado y 1 quitado (vuelve a estar disponible)' in html
    assert {r.folio_id for r in EntregaFolio.query} == {b.id, c.id}
    assert {r.entregaId for r in EntregaFolio.query} == {entrega.id}
    assert _estado(a) == 'disponible' and _estado(c) == 'entregado'


def test_cruce_con_otra_entrega_no_guarda_y_nombra_folios_y_centro(auth_client, tipo, centro):
    a, b = _folios(tipo, 100, 101)
    primera = _entregar(auth_client, centro, [a])
    segunda = _entregar(auth_client, centro, [b])

    html = _editar_entrega(auth_client, primera, [a, b],
                           fechaEntrega='2026-09-03').get_data(as_text=True)
    assert 'No se guardó: 1 folio se cruza con otra entrega' in html
    assert f'entrega #{segunda.id} ({centro.name}): {tipo.name} 2026 101' in html
    assert EntregaFolio.query.filter_by(folio_id=b.id).one().entregaId == segunda.id
    db.session.refresh(primera)
    assert primera.fecha.isoformat() == '2026-09-01', 'tampoco cambia el encabezado'

    # La API del editor avisa la superposición (con el centro) antes de enviar.
    datos = auth_client.get(f'/entregas/{primera.id}/api/folios?tipo={tipo.id}&anio=2026').get_json()
    assert [i['folio'] for i in datos['libres']] == [100]
    assert datos['ocupados'] == [{'folio': 101, 'encabezado': segunda.id, 'centro': centro.name}]


def test_un_rango_que_cruza_bloquea_aunque_sus_ids_no_viajen(auth_client, tipo, centro):
    """El JS manda solo los ids libres; los rangos escritos revelan el cruce."""
    a, b, c = _folios(tipo, 100, 101, 102)
    primera = _entregar(auth_client, centro, [a])
    segunda = _entregar(auth_client, centro, [b])
    rangos = [{'tipo': tipo.id, 'anio': 2026, 'desde': 100, 'hasta': 102}]

    html = _editar_entrega(auth_client, primera, [a, c],
                           rangos=json.dumps(rangos)).get_data(as_text=True)
    assert f'entrega #{segunda.id} ({centro.name})' in html
    assert EntregaFolio.query.filter_by(entregaId=primera.id).count() == 1
    assert _estado(c) == 'disponible'


def test_rangos_invalidos_se_rechazan(auth_client, tipo, centro):
    (a,) = _folios(tipo, 100)
    entrega = _entregar(auth_client, centro, [a])
    html = _editar_entrega(auth_client, entrega, [a], rangos='[{"tipo": "x"}]').get_data(as_text=True)
    assert 'rangos enviados no son válidos' in html


def test_no_quita_un_folio_ya_devuelto(auth_client, tipo, centro):
    a, b = _folios(tipo, 100, 101)
    entrega = _entregar(auth_client, centro, [a, b])
    auth_client.post('/devoluciones/create', data={
        'centroId': centro.id, 'folio_ids': [a.id], 'fechaDevolucion': '2026-09-10'})

    html = _editar_entrega(auth_client, entrega, [b]).get_data(as_text=True)
    assert 'anule antes su devolución' in html
    assert EntregaFolio.query.count() == 2 and _estado(a) == 'devuelto'


def test_no_deja_la_entrega_sin_folios(auth_client, tipo, centro):
    (a,) = _folios(tipo, 100)
    entrega = _entregar(auth_client, centro, [a])
    html = _editar_entrega(auth_client, entrega, []).get_data(as_text=True)
    assert 'al menos un folio' in html
    assert EntregaFolio.query.count() == 1


def test_editor_precarga_los_rangos(auth_client, tipo, centro):
    folios = _folios(tipo, 100, 101, 105)
    entrega = _entregar(auth_client, centro, folios)
    html = auth_client.get(f'/entregas/{entrega.id}/edit').get_data(as_text=True)
    assert 'value="100"' in html and 'value="101"' in html and 'value="105"' in html
    assert 'name="editar_folios"' in html and 'data-confirm-factura' in html


def test_devolucion_agrega_pendientes_y_quita_folios(auth_client, tipo, centro):
    a, b, c = _folios(tipo, 100, 101, 102)
    _entregar(auth_client, centro, [a, b, c])
    auth_client.post('/devoluciones/create', data={
        'centroId': centro.id, 'folio_ids': [a.id, b.id], 'fechaDevolucion': '2026-09-10'})
    dev = Devolucion.query.one()

    html = auth_client.post(f'/devoluciones/{dev.id}/edit', data={
        'fechaDevolucion': '2026-09-10', 'editar_folios': '1',
        'folio_ids': [b.id, c.id]}, follow_redirects=True).get_data(as_text=True)
    assert 'vuelve a estar entregado' in html
    assert {r.folio_id for r in DevolucionFolio.query} == {b.id, c.id}
    assert _estado(a) == 'entregado' and _estado(c) == 'devuelto'


def test_devolucion_no_toma_folios_de_otra_devolucion(auth_client, tipo, centro):
    a, b = _folios(tipo, 100, 101)
    _entregar(auth_client, centro, [a, b])
    for f in (a, b):
        auth_client.post('/devoluciones/create', data={
            'centroId': centro.id, 'folio_ids': [f.id], 'fechaDevolucion': '2026-09-10'})
    primera, segunda = Devolucion.query.order_by(Devolucion.id).all()

    html = auth_client.post(f'/devoluciones/{primera.id}/edit', data={
        'fechaDevolucion': '2026-09-10', 'editar_folios': '1',
        'folio_ids': [a.id, b.id]}, follow_redirects=True).get_data(as_text=True)
    assert 'No se guardó: 1 folio se cruza con otra devolución' in html
    assert f'devolución #{segunda.id} ({centro.name}): {tipo.name} 2026 101' in html
    assert DevolucionFolio.query.filter_by(devolucionId=primera.id).count() == 1
