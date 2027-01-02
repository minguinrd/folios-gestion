"""Datos de defunción: módulo solo para admin y usuarios con permiso, y cada
usuario sin rol admin ve únicamente los folios que él mismo capturó."""

from io import BytesIO

import pytest
from openpyxl import load_workbook

from app.extensions import db
from app.models.defuncion_dato import DefuncionDato
from app.models.permiso_usuario import PermisoUsuario
from app.services.defunciones import CapturaError, guardar
from tests.conftest import make_folio, make_user, tabla_excel


@pytest.fixture()
def tipo_def(tipo):
    tipo.captura_defuncion = True
    db.session.commit()
    return tipo


def _entrar(client, usuario):
    resp = client.post('/auth/login', data={'username': usuario.username,
                                            'password': 'pass12345'})
    assert resp.status_code == 302
    return client


def _conceder(usuario, clave):
    db.session.add(PermisoUsuario(user_id=usuario.id, permiso=clave))
    db.session.commit()


@pytest.fixture()
def escenario(app, tipo_def, operador, admin):
    """operador capturó 1 y 2; otro capturó 3; el 4 está pendiente."""
    otro = make_user('otrousuario', 'operador')
    f = {n: make_folio(tipo_def, numero=n) for n in (1, 2, 3, 4)}
    db.session.add_all([
        DefuncionDato(folio_id=f[1].id, edad=30, pregunta14=1, user_id=operador.id),
        DefuncionDato(folio_id=f[2].id, edad=40, pregunta14=5, user_id=operador.id),
        DefuncionDato(folio_id=f[3].id, edad=50, pregunta14=1, user_id=otro.id),
    ])
    db.session.commit()
    return {'folios': f, 'otro': otro}


def _numeros_listados(html):
    return {n for n in (1, 2, 3, 4) if f'data-folio="{n}"' in html}


# ------------------------------------------------------------------ acceso

@pytest.mark.parametrize('ruta', ['/defunciones/', '/defunciones/export/excel',
                                  '/defunciones/export/pdf', '/defunciones/capturar',
                                  '/defunciones/importar', '/defunciones/plantilla'])
def test_sin_permiso_ninguna_ruta_del_modulo_abre(auth_client, escenario, ruta):
    resp = auth_client.get(ruta)
    assert resp.status_code == 302
    assert resp.headers['Location'].endswith('/dashboard/')


def test_sin_permiso_el_menu_no_muestra_el_modulo(auth_client, escenario):
    html = auth_client.get('/dashboard/').get_data(as_text=True)
    assert url_defunciones() not in html


def url_defunciones():
    return 'href="/defunciones/"'


def test_operador_ya_no_captura_por_defecto(auth_client, escenario):
    resp = auth_client.post('/defunciones/guardar', data={
        'folio_id': escenario['folios'][4].id, 'edad': '20', 'pregunta14': '1', 'pregunta22': '6'})
    assert resp.status_code == 302
    assert db.session.query(DefuncionDato).filter_by(
        folio_id=escenario['folios'][4].id).first() is None


@pytest.mark.parametrize('clave', ['defunciones.capturar', 'defunciones.importar'])
def test_con_permiso_concedido_abre_el_listado_y_el_menu(client, operador, escenario, clave):
    _conceder(operador, clave)
    _entrar(client, operador)
    assert client.get('/defunciones/').status_code == 200
    assert url_defunciones() in client.get('/dashboard/').get_data(as_text=True)


def test_admin_entra_sin_conceder_nada(admin_client, escenario):
    assert admin_client.get('/defunciones/').status_code == 200


# ------------------------------------------------------------------ alcance

def test_usuario_con_permiso_solo_ve_lo_que_capturo(client, operador, escenario):
    _conceder(operador, 'defunciones.capturar')
    _entrar(client, operador)
    html = client.get('/defunciones/?anioCert=').get_data(as_text=True)
    assert _numeros_listados(html) == {1, 2}


def test_usuario_con_permiso_no_ve_pendientes_ni_con_el_filtro(client, operador, escenario):
    _conceder(operador, 'defunciones.capturar')
    _entrar(client, operador)
    html = client.get('/defunciones/?anioCert=&captura=pendiente').get_data(as_text=True)
    assert 4 not in _numeros_listados(html)
    assert 'id="captura"' not in html


def test_usuario_con_permiso_no_encuentra_folio_ajeno_por_busqueda(client, operador, escenario):
    _conceder(operador, 'defunciones.capturar')
    _entrar(client, operador)
    html = client.get('/defunciones/?busqueda=3').get_data(as_text=True)
    assert _numeros_listados(html) == set()


def test_admin_ve_todo_lo_capturado_sin_pendientes(admin_client, escenario):
    html = admin_client.get('/defunciones/?anioCert=').get_data(as_text=True)
    assert _numeros_listados(html) == {1, 2, 3}
    assert 'id="captura"' not in html


def test_exports_del_usuario_solo_llevan_sus_folios(client, operador, escenario):
    _conceder(operador, 'defunciones.capturar')
    _entrar(client, operador)
    resp = client.get('/defunciones/export/excel?anioCert=')
    filas = tabla_excel(load_workbook(BytesIO(resp.data)).active)[1:]
    assert sorted(f[0] for f in filas) == [1, 2]


def test_export_del_admin_lleva_todo_lo_capturado(admin_client, escenario):
    resp = admin_client.get('/defunciones/export/excel?anioCert=')
    filas = tabla_excel(load_workbook(BytesIO(resp.data)).active)[1:]
    assert sorted(f[0] for f in filas) == [1, 2, 3]


# ------------------------------------------------- no tocar lo de otro usuario

def test_servicio_bloquea_sobrescribir_captura_ajena(escenario, operador):
    ajeno = escenario['folios'][3]
    with pytest.raises(CapturaError, match='otro usuario'):
        guardar(ajeno, 20, 5, 6, operador.id, solo_propios=True)
    assert ajeno.defuncion.edad == 50


@pytest.fixture()
def en_request(app):
    # log_audit lee request.remote_addr (igual que test_defunciones_servicio).
    with app.test_request_context():
        yield


def test_servicio_permite_corregir_lo_propio_y_capturar_pendientes(escenario, operador, en_request):
    assert guardar(escenario['folios'][1], 31, 1, 6, operador.id, solo_propios=True) == 'UPDATE'
    assert guardar(escenario['folios'][4], 20, 5, 6, operador.id, solo_propios=True) == 'INSERT'


def test_servicio_sin_solo_propios_conserva_el_comportamiento_de_admin(escenario, admin, en_request):
    assert guardar(escenario['folios'][3], 20, 5, 6, admin.id) == 'UPDATE'


def test_guardar_via_http_rechaza_folio_ajeno(client, operador, escenario):
    _conceder(operador, 'defunciones.capturar')
    _entrar(client, operador)
    resp = client.post('/defunciones/guardar', data={
        'folio_id': escenario['folios'][3].id, 'edad': '20', 'pregunta14': '5', 'pregunta22': '6'},
        headers={'Accept': 'application/json'})
    assert resp.status_code == 400
    assert 'otro usuario' in resp.get_json()['error']
    assert db.session.get(DefuncionDato, escenario['folios'][3].defuncion.id).edad == 50


def test_api_folio_no_filtra_datos_ajenos(client, operador, escenario):
    _conceder(operador, 'defunciones.capturar')
    _entrar(client, operador)
    d = client.get('/defunciones/api/folio?numero=3').get_json()
    assert d['edad'] is None and d['pregunta14'] is None
    assert 'otro usuario' in d['bloqueado']
    propio = client.get('/defunciones/api/folio?numero=1').get_json()
    assert propio['edad'] == 30 and 'bloqueado' not in propio


def test_api_folio_el_admin_ve_datos_de_cualquiera(admin_client, escenario):
    d = admin_client.get('/defunciones/api/folio?numero=3').get_json()
    assert d['edad'] == 50 and 'bloqueado' not in d


# ------------------------------------------------------------------- detalle

def test_detalle_oculta_datos_ajenos_a_no_admin(client, operador, escenario):
    _conceder(operador, 'defunciones.capturar')
    _entrar(client, operador)
    html = client.get(f"/folios/{escenario['folios'][3].id}").get_data(as_text=True)
    assert 'data-edad="50"' not in html
    assert 'otro usuario' in html
    propio = client.get(f"/folios/{escenario['folios'][1].id}").get_data(as_text=True)
    assert 'data-edad="30"' in propio


def test_detalle_sin_permiso_no_muestra_la_tarjeta(auth_client, escenario):
    html = auth_client.get(f"/folios/{escenario['folios'][1].id}").get_data(as_text=True)
    assert 'id="datos-defuncion"' not in html


def test_detalle_admin_ve_datos_de_todos(admin_client, escenario):
    html = admin_client.get(f"/folios/{escenario['folios'][3].id}").get_data(as_text=True)
    assert 'data-edad="50"' in html
