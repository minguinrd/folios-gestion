"""Exports del listado de Folios: traen lo mismo que la tabla filtrada."""

from io import BytesIO

from openpyxl import load_workbook

from tests.conftest import make_folio


def _seed(tipo):
    make_folio(tipo, numero=1001, estado='entregado', digitado=True, escaneado=True)
    make_folio(tipo, numero=1002, estado='entregado', digitado=True, escaneado=False)
    make_folio(tipo, numero=1003, estado='disponible', digitado=False, escaneado=True)
    make_folio(tipo, numero=1004, estado='entregado', digitado=False, escaneado=False)


def _folios_excel(resp):
    ws = load_workbook(BytesIO(resp.data)).active
    return {fila[0] for fila in ws.iter_rows(min_row=2, values_only=True)}


def test_excel_respeta_filtros_del_listado(auth_client, tipo):
    _seed(tipo)
    resp = auth_client.get('/folios/export/excel?estado=entregado&digitado=si&escaneado=no')
    assert resp.status_code == 200
    assert resp.mimetype == 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    assert _folios_excel(resp) == {1002}
    assert _folios_excel(auth_client.get('/folios/export/excel')) == {1001, 1002, 1003, 1004}
    assert _folios_excel(auth_client.get('/folios/export/excel?busqueda=100')) == {1001, 1002, 1003, 1004}
    assert _folios_excel(auth_client.get('/folios/export/excel?busqueda=1003')) == {1003}


def test_exports_requieren_login(client):
    assert client.get('/folios/export/excel').status_code == 302
    assert client.get('/folios/export/pdf').status_code == 302


def test_botones_llevan_los_filtros_activos(auth_client, tipo):
    html = auth_client.get('/folios/?estado=entregado&digitado=si').get_data(as_text=True)
    assert '/folios/export/excel?estado=entregado&amp;digitado=si' in html
    assert '/folios/export/pdf?estado=entregado&amp;digitado=si' in html


def test_pdf_sobre_el_tope_vuelve_al_listado_con_filtros(auth_client, tipo, app):
    _seed(tipo)
    app.config['REPORTE_PDF_MAX_FILAS'] = 2
    resp = auth_client.get('/folios/export/pdf?estado=entregado')
    assert resp.status_code == 302
    assert resp.headers['Location'].endswith('/folios/?estado=entregado')


def test_pdf_genera_documento(auth_client, tipo):
    _seed(tipo)
    resp = auth_client.get('/folios/export/pdf?digitado=si')
    assert resp.status_code == 200
    assert resp.data.startswith(b'%PDF')


def test_filtro_por_centro_de_salud(auth_client, tipo, folio_entregado, centro):
    make_folio(tipo, numero=2000)  # disponible: no entregado a ningún centro
    from app.extensions import db
    db.session.commit()
    todos = _folios_excel(auth_client.get('/folios/export/excel?anioCert='))
    assert todos == {1000, 2000}
    url = f'/folios/export/excel?anioCert=&centroId={centro.id}'
    assert _folios_excel(auth_client.get(url)) == {1000}

    html = auth_client.get(f'/folios/?anioCert=&centroId={centro.id}').get_data(as_text=True)
    assert f'<option value="{centro.id}" selected>Centro de Prueba</option>' in html
    assert '>2000<' not in html
    assert '>2000<' in auth_client.get('/folios/?anioCert=').get_data(as_text=True)
