from tests.conftest import make_folio


def _numeros(client, qs):
    html = client.get('/folios/?' + qs).get_data(as_text=True)
    return {n for n in (1001, 1002, 1003, 1004) if f'>{n}<' in html or f'>{n}</' in html}


def test_filtros_digitado_escaneado_combinables(auth_client, tipo):
    t = tipo
    make_folio(t, numero=1001, estado='entregado', digitado=True, escaneado=True)
    make_folio(t, numero=1002, estado='entregado', digitado=True, escaneado=False)
    make_folio(t, numero=1003, estado='disponible', digitado=False, escaneado=True)
    make_folio(t, numero=1004, estado='entregado', digitado=False, escaneado=False)

    assert _numeros(auth_client, 'digitado=si') == {1001, 1002}
    assert _numeros(auth_client, 'digitado=no') == {1003, 1004}
    assert _numeros(auth_client, 'escaneado=si') == {1001, 1003}
    assert _numeros(auth_client, 'digitado=si&escaneado=no') == {1002}
    assert _numeros(auth_client, 'estado=entregado&digitado=no&escaneado=no') == {1004}
    # valor desconocido = sin filtrar
    assert _numeros(auth_client, 'digitado=xx') == {1001, 1002, 1003, 1004}


def test_estado_ya_no_ofrece_banderas(auth_client):
    html = auth_client.get('/folios/').get_data(as_text=True)
    assert 'name="digitado"' in html and 'name="escaneado"' in html
    assert 'value="digitado"' not in html and 'value="escaneado"' not in html
