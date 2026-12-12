"""Resumen de selección de folios (inicial/final/cantidad) en crear entrega y devolución."""


def get(client, ruta):
    resp = client.get(ruta)
    assert resp.status_code == 200, f'{ruta} devolvió {resp.status_code}'
    return resp.get_data(as_text=True)


def test_entregas_create_muestra_resumen(auth_client):
    # El resumen es el pie de la tabla de ítems: total por tipo y total general.
    html = get(auth_client, '/entregas/create')
    assert 'id="factura-pie"' in html, 'falta el pie con totales'
    assert 'data-total' in html


def test_devoluciones_create_muestra_resumen(auth_client, centro):
    html = get(auth_client, '/devoluciones/create')
    assert 'id="factura-pie"' in html, 'falta el pie con totales'
    assert 'data-total' in html
