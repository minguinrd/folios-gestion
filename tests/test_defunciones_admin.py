"""BIRMM: pregunta 22 (nullable para lo ya capturado) y editar/eliminar solo admin."""

import pytest

from app.extensions import db
from app.models.audit_log import AuditLog
from app.models.defuncion_dato import DefuncionDato
from app.models.permiso_usuario import PermisoUsuario
from app.services.defunciones import parsear_p22
from tests.conftest import make_folio

JSON = {'Accept': 'application/json'}


@pytest.fixture()
def capturado(app, tipo, operador):
    """Folio 1 capturado antes de existir la pregunta 22 (pregunta22 NULL)."""
    tipo.captura_defuncion = True
    f = make_folio(tipo, numero=1)
    db.session.add(DefuncionDato(folio_id=f.id, edad=30, pregunta14=1, user_id=operador.id))
    db.session.commit()
    return f


@pytest.mark.parametrize('valor, esperado', [
    (4, 4), ('9', 9), (' 2. Accidente de tránsito ', 2), ('accidente de transito', 2),
    ('No violenta', 6), ('vacia', 9),
])
def test_parsear_p22_ok(valor, esperado):
    assert parsear_p22(valor) == esperado


@pytest.mark.parametrize('valor', [0, 10, '', None, True, 'Quizás'])
def test_parsear_p22_invalida(valor):
    with pytest.raises(ValueError, match='Pregunta 22 inválida'):
        parsear_p22(valor)


def test_registro_previo_queda_con_p22_nula_y_se_lista(admin_client, capturado):
    assert capturado.defuncion.pregunta22 is None
    html = admin_client.get('/defunciones/').get_data(as_text=True)
    assert 'data-folio="1"' in html and '<th>Pregunta 22</th>' in html


def test_captura_exige_p22(admin_client, tipo):
    tipo.captura_defuncion = True
    f = make_folio(tipo, numero=2)
    db.session.commit()
    resp = admin_client.post('/defunciones/guardar', headers=JSON,
                             data={'folio_id': f.id, 'edad': '30', 'pregunta14': '1'})
    assert resp.status_code == 400
    assert resp.get_json()['error'] == 'Pregunta 22 inválida'
    resp = admin_client.post('/defunciones/guardar', headers=JSON,
                             data={'folio_id': f.id, 'edad': '30', 'pregunta14': '1',
                                   'pregunta22': '5'})
    assert resp.status_code == 200
    assert f.defuncion.pregunta22 == 5


def test_admin_ve_acciones(admin_client, capturado):
    html = admin_client.get('/defunciones/').get_data(as_text=True)
    assert f'/defunciones/{capturado.id}/editar' in html
    assert f'/defunciones/{capturado.id}/eliminar' in html


def test_admin_completa_p22_de_un_registro_previo(admin_client, capturado, admin):
    html = admin_client.get(f'/defunciones/{capturado.id}/editar').get_data(as_text=True)
    assert 'name="pregunta22"' in html and 'value="30"' in html
    resp = admin_client.post(f'/defunciones/{capturado.id}/editar?anioCert=',
                             data={'edad': '31', 'pregunta14': '1', 'pregunta22': '4'})
    assert resp.status_code == 302
    assert resp.headers['Location'].endswith('/defunciones/?anioCert=')  # conserva «Todos»
    d = capturado.defuncion
    assert (d.edad, d.pregunta14, d.pregunta22, d.user_id) == (31, 1, 4, admin.id)
    log = AuditLog.query.filter_by(tabla='defuncion_datos', accion='UPDATE').one()
    assert log.datos_anteriores['pregunta22'] is None and log.datos_nuevos['pregunta22'] == 4


def test_editar_valores_invalidos_no_guarda(admin_client, capturado):
    resp = admin_client.post(f'/defunciones/{capturado.id}/editar',
                             data={'edad': '31', 'pregunta14': '1', 'pregunta22': '10'})
    assert resp.status_code == 200
    assert 'Pregunta 22 inválida' in resp.get_data(as_text=True)
    assert capturado.defuncion.edad == 30


def test_admin_elimina_y_audita(admin_client, capturado):
    resp = admin_client.post(f'/defunciones/{capturado.id}/eliminar')
    assert resp.status_code == 302
    assert DefuncionDato.query.count() == 0
    log = AuditLog.query.filter_by(tabla='defuncion_datos', accion='DELETE').one()
    assert log.datos_anteriores['edad'] == 30


def test_eliminar_folio_sin_datos_avisa(admin_client, tipo):
    f = make_folio(tipo, numero=5)
    db.session.commit()
    resp = admin_client.post(f'/defunciones/{f.id}/eliminar', follow_redirects=True)
    assert 'no tiene datos BIRMM' in resp.get_data(as_text=True)


def test_operador_con_permiso_no_edita_ni_elimina(client, operador, capturado):
    for clave in ('defunciones.capturar', 'defunciones.importar'):
        db.session.add(PermisoUsuario(user_id=operador.id, permiso=clave))
    db.session.commit()
    client.post('/auth/login', data={'username': operador.username, 'password': 'pass12345'})
    html = client.get('/defunciones/').get_data(as_text=True)
    assert 'data-folio="1"' in html and '/editar' not in html and '/eliminar' not in html
    assert client.get(f'/defunciones/{capturado.id}/editar').status_code in (302, 403)
    assert client.post(f'/defunciones/{capturado.id}/editar',
                       data={'edad': '40', 'pregunta14': '2', 'pregunta22': '1'}).status_code in (302, 403)
    assert client.post(f'/defunciones/{capturado.id}/eliminar').status_code in (302, 403)
    d = DefuncionDato.query.one()
    assert (d.edad, d.pregunta22) == (30, None)
