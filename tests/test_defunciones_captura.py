"""Pantalla de captura rápida de datos de defunción (/defunciones/capturar)."""

import pytest

from app.extensions import db
from app.models.defuncion_dato import DefuncionDato
from app.services.defunciones import ERROR_EDAD
from tests.conftest import make_folio, make_user

JSON = {'Accept': 'application/json'}


@pytest.fixture()
def tipo_def(tipo):
    tipo.captura_defuncion = True
    db.session.commit()
    return tipo


def _login(client, user):
    resp = client.post('/auth/login', data={'username': user.username, 'password': 'pass12345'})
    assert resp.status_code == 302


def test_capturar_sin_acceso_al_modulo_va_al_dashboard(client, app, tipo_def):
    _login(client, make_user('lector', 'lectura'))
    resp = client.get('/defunciones/capturar')
    assert resp.status_code == 302
    assert resp.headers['Location'].endswith('/dashboard/')


def test_capturar_con_solo_importar_vuelve_al_listado(client, app, tipo_def):
    from app.models.permiso_usuario import PermisoUsuario
    usuario = make_user('soloimporta', 'operador')
    db.session.add(PermisoUsuario(user_id=usuario.id, permiso='defunciones.importar'))
    db.session.commit()
    _login(client, usuario)
    resp = client.get('/defunciones/capturar')
    assert resp.status_code == 302
    assert resp.headers['Location'].endswith('/defunciones/')


def test_capturar_pagina_ok(admin_client, tipo_def):
    resp = admin_client.get('/defunciones/capturar')
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert 'id="captura-folio"' in html
    assert 'defunciones_captura.js' in html


def test_api_folio_ok(admin_client, folio_entregado, tipo_def):
    resp = admin_client.get(f'/defunciones/api/folio?numero={folio_entregado.folio}&anio=2026')
    assert resp.status_code == 200
    data = resp.get_json()
    assert data['id'] == folio_entregado.id
    assert data['centro'] == 'Centro de Prueba'
    assert data['estado'] == 'entregado'
    assert data['edad'] is None and data['pregunta14'] is None
    assert 'bloqueado' not in data


def test_api_folio_nulo_bloqueado(admin_client, tipo_def):
    make_folio(tipo_def, numero=7, nulo=True)
    db.session.commit()
    data = admin_client.get('/defunciones/api/folio?numero=7').get_json()
    assert data['bloqueado'] == 'Folio nulo: no admite datos de defunción.'


def test_api_folio_ambiguo_409(admin_client, tipo_def):
    make_folio(tipo_def, 2025, 7, rangoId=1)
    make_folio(tipo_def, 2026, 7, rangoId=2)
    db.session.commit()
    resp = admin_client.get('/defunciones/api/folio?numero=7')
    assert resp.status_code == 409
    assert resp.get_json()['error'] == 'Ambiguo: indique año y tipo'


def test_api_folio_no_existe_404(admin_client, tipo_def):
    resp = admin_client.get('/defunciones/api/folio?numero=99')
    assert resp.status_code == 404
    assert resp.get_json()['error'] == 'No existe'


def test_api_folio_ignora_tipos_sin_captura(admin_client, tipo_def):
    from app.models.tipo_certificado import TipoCertificado
    otro = TipoCertificado(name='Nacimientos')
    db.session.add(otro)
    db.session.flush()
    make_folio(otro, numero=7, rangoId=2)
    f = make_folio(tipo_def, numero=7, rangoId=1)
    db.session.commit()
    data = admin_client.get('/defunciones/api/folio?numero=7').get_json()
    assert data['id'] == f.id


def test_api_folio_tipo_sin_captura_422(admin_client, tipo):
    make_folio(tipo, numero=7)
    db.session.commit()
    resp = admin_client.get(f'/defunciones/api/folio?numero=7&tipo={tipo.id}')
    assert resp.status_code == 422
    assert 'no admite datos de defunción' in resp.get_json()['error']


def test_guardar_json_ok_crea(admin_client, folio, tipo_def):
    resp = admin_client.post('/defunciones/guardar', headers=JSON,
                            data={'folio_id': folio.id, 'edad': '45', 'pregunta14': '1', 'pregunta22': '6'})
    assert resp.status_code == 200
    assert resp.get_json() == {'ok': True, 'accion': 'INSERT', 'folio': folio.folio}
    d = DefuncionDato.query.one()
    assert (d.edad, d.pregunta14) == (45, 1)


def test_guardar_folio_nulo_400_no_escribe(admin_client, tipo_def):
    f = make_folio(tipo_def, nulo=True)
    db.session.commit()
    resp = admin_client.post('/defunciones/guardar', headers=JSON,
                            data={'folio_id': f.id, 'edad': '45', 'pregunta14': '1', 'pregunta22': '6'})
    assert resp.status_code == 400
    assert resp.get_json()['error'] == 'Folio nulo: no admite datos de defunción.'
    assert DefuncionDato.query.count() == 0


def test_guardar_tipo_desactivado_400(admin_client, folio, tipo_def):
    admin_client.post('/defunciones/guardar', headers=JSON,
                     data={'folio_id': folio.id, 'edad': '45', 'pregunta14': '1', 'pregunta22': '6'})
    tipo_def.captura_defuncion = False
    db.session.commit()
    resp = admin_client.post('/defunciones/guardar', headers=JSON,
                            data={'folio_id': folio.id, 'edad': '50', 'pregunta14': '5', 'pregunta22': '6'})
    assert resp.status_code == 400
    d = DefuncionDato.query.one()
    assert (d.edad, d.pregunta14) == (45, 1)


@pytest.mark.parametrize('edad, p14, error', [
    ('200', '1', ERROR_EDAD), ('', '1', ERROR_EDAD), ('9', '1', ERROR_EDAD),
    ('50', '1', ERROR_EDAD), ('10', '', 'Pregunta 14 inválida'),
])
def test_guardar_valores_invalidos_400(admin_client, folio, tipo_def, edad, p14, error):
    resp = admin_client.post('/defunciones/guardar', headers=JSON,
                            data={'folio_id': folio.id, 'edad': edad, 'pregunta14': p14, 'pregunta22': '6'})
    assert resp.status_code == 400
    assert resp.get_json()['error'] == error
    assert DefuncionDato.query.count() == 0


def test_guardar_folio_inexistente_400(admin_client, tipo_def):
    resp = admin_client.post('/defunciones/guardar', headers=JSON,
                            data={'folio_id': '999', 'edad': '45', 'pregunta14': '1', 'pregunta22': '6'})
    assert resp.status_code == 400


def test_guardar_sin_json_redirect_flash(admin_client, folio, tipo_def):
    resp = admin_client.post('/defunciones/guardar',
                            data={'folio_id': folio.id, 'edad': '45', 'pregunta14': '5', 'pregunta22': '6',
                                  'anio': '2026', 'tipo': str(tipo_def.id)})
    assert resp.status_code == 302
    assert '/defunciones/capturar' in resp.headers['Location']
    assert 'anio=2026' in resp.headers['Location']
    assert DefuncionDato.query.one().pregunta14 == 5


def test_guardar_requiere_permiso(client, app, folio, tipo_def):
    _login(client, make_user('lector', 'lectura'))
    client.post('/defunciones/guardar', headers=JSON,
                data={'folio_id': folio.id, 'edad': '45', 'pregunta14': '1', 'pregunta22': '6'})
    assert DefuncionDato.query.count() == 0


def test_recientes_max_10(admin_client, tipo_def):
    folios = [make_folio(tipo_def, numero=n) for n in range(1, 13)]
    db.session.commit()
    for f in folios:
        admin_client.post('/defunciones/guardar', headers=JSON,
                         data={'folio_id': f.id, 'edad': '20', 'pregunta14': '1', 'pregunta22': '6'})
    with admin_client.session_transaction() as s:
        recientes = s['defunciones_recientes']
    assert recientes == [f.id for f in reversed(folios)][:10]
    html = admin_client.get('/defunciones/capturar').get_data(as_text=True)
    assert f'/folios/{folios[-1].id}' in html


def test_sidebar_muestra_datos_defuncion(admin_client):
    html = admin_client.get('/dashboard/').get_data(as_text=True)
    assert 'BIRMM' in html
    assert '/defunciones/' in html


def test_permisos_en_catalogo():
    from app.services.permisos import PERMISOS
    assert PERMISOS['defunciones.capturar'][1] == 'admin'  # módulo cerrado: admin + grants
    assert PERMISOS['defunciones.importar'][1] == 'admin'
