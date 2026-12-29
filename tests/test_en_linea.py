from datetime import timedelta

from app.extensions import db
from app.models import Usuario
from app.utils import utcnow
from tests.conftest import make_user


def test_requiere_login(client):
    assert client.get('/api/en-linea').status_code == 302


def test_cuenta_al_usuario_que_late(auth_client):
    assert auth_client.get('/api/en-linea').get_json() == {
        'total': 1, 'usuarios': [{'nombre': 'Operador', 'foto': None, 'yo': True}]}


def test_ventana_y_activos(auth_client, app):
    viejo = make_user('viejo')
    inactivo = make_user('inactivo')
    reciente = make_user('reciente')
    viejo.ultima_actividad = utcnow() - timedelta(minutes=5)
    inactivo.ultima_actividad = utcnow()
    inactivo.activo = False
    reciente.ultima_actividad = utcnow() - timedelta(seconds=30)
    db.session.commit()
    # yo + reciente; ni el expirado ni el desactivado
    datos = auth_client.get('/api/en-linea').get_json()
    assert datos['total'] == 2
    assert [(u['nombre'], u['yo']) for u in datos['usuarios']] == [('Operador', True), ('Reciente', False)]


def test_lista_trae_la_foto_de_los_demas(auth_client, app):
    otro = make_user('ana')
    otro.ultima_actividad = utcnow()
    otro.foto, otro.foto_mime = b'\xff\xd8\xffx', 'image/jpeg'
    db.session.commit()
    ana = auth_client.get('/api/en-linea').get_json()['usuarios'][0]
    assert ana['nombre'] == 'Ana'
    assert auth_client.get(ana['foto']).data == b'\xff\xd8\xffx'


def test_latido_no_toca_updated_at(auth_client, operador):
    antes = operador.updated_at
    auth_client.get('/api/en-linea')
    db.session.expire_all()
    u = db.session.get(Usuario, operador.id)
    assert u.ultima_actividad is not None
    assert u.updated_at == antes


def test_navbar_muestra_contador(auth_client):
    html = auth_client.get('/dashboard/').get_data(as_text=True)
    assert html.index('usuarios-en-linea') < html.index('id="theme-toggle"')


def test_salir_quita_de_en_linea_al_momento(auth_client, operador):
    antes = operador.updated_at
    auth_client.get('/api/en-linea')
    auth_client.post('/auth/logout')
    db.session.expire_all()
    u = db.session.get(Usuario, operador.id)
    assert u.ultima_actividad is None
    assert u.updated_at == antes
