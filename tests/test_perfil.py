"""Mi perfil: cada quien cambia su nombre, su foto y su contraseña."""

import io
import json

import pytest
from sqlalchemy import inspect

from app.extensions import db
from app.models import AuditLog, Usuario
from app.services.backup import _json_default, crear_backup, restaurar_backup

JPG = b'\xff\xd8\xff' + b'x' * 100


def _foto(datos=JPG, nombre='foto.jpg', name='Ana Pérez'):
    return {'name': name, 'foto': (io.BytesIO(datos), nombre)}


def _clave(actual='pass12345', nueva='nueva123', confirma=None):
    return {'clave-actual': actual, 'clave-password': nueva,
            'clave-confirm_password': confirma or nueva}


@pytest.mark.parametrize('ruta,metodo', [
    ('/perfil/', 'get'), ('/perfil/', 'post'), ('/perfil/foto/1', 'get'),
    ('/perfil/contrasena', 'post'), ('/perfil/quitar-foto', 'post')])
def test_exige_sesion(client, ruta, metodo):
    resp = getattr(client, metodo)(ruta)
    assert resp.status_code == 302 and '/auth/login' in resp.location


def test_cambia_nombre_y_nada_mas(auth_client, operador):
    auth_client.post('/perfil/', data={'name': ' Ana Pérez ', 'rol': 'admin',
                                       'username': 'otro', 'email': 'x@y.z'})
    db.session.refresh(operador)
    assert (operador.name, operador.rol, operador.username) == ('Ana Pérez', 'operador', 'operador')
    assert AuditLog.query.filter_by(tabla='usuarios', accion='UPDATE').count() == 1


def test_foto_se_guarda_se_sirve_y_se_quita(auth_client, operador):
    assert auth_client.get(f'/perfil/foto/{operador.id}').status_code == 404
    auth_client.post('/perfil/', data=_foto())
    resp = auth_client.get(f'/perfil/foto/{operador.id}')
    assert (resp.data, resp.mimetype) == (JPG, 'image/jpeg')
    assert 'private' in resp.headers['Cache-Control']
    assert f'/perfil/foto/{operador.id}?v=' in auth_client.get('/dashboard/').get_data(as_text=True)

    auth_client.post('/perfil/quitar-foto')
    assert auth_client.get(f'/perfil/foto/{operador.id}').status_code == 404


@pytest.mark.parametrize('datos,nombre,mensaje', [
    (b'<svg/>', 'x.svg', 'solo archivos'),
    (b'x' * (200 * 1024 + 1), 'x.jpg', 'máximo 200 KB'),
    (b'', 'x.png', 'está vacío')])
def test_foto_invalida_no_guarda_nada(auth_client, operador, datos, nombre, mensaje):
    resp = auth_client.post('/perfil/', data=_foto(datos, nombre))
    assert mensaje in resp.get_data(as_text=True)
    db.session.refresh(operador)
    assert operador.foto_mime is None and operador.name == 'Operador'


def test_cambia_contrasena(auth_client, operador):
    auth_client.post('/perfil/contrasena', data=_clave())
    db.session.refresh(operador)
    assert operador.check_password('nueva123')
    log = AuditLog.query.filter_by(tabla='usuarios', accion='UPDATE').one()
    assert 'nueva123' not in str(log.datos_nuevos)


@pytest.mark.parametrize('datos,mensaje', [
    (_clave(actual='mala'), 'contraseña actual no es correcta'),
    (_clave(nueva='corta'), 'al menos 6 caracteres'),
    (_clave(confirma='distinta1'), 'no coinciden')])
def test_contrasena_rechazada(auth_client, operador, datos, mensaje):
    resp = auth_client.post('/perfil/contrasena', data=datos)
    assert mensaje in resp.get_data(as_text=True)
    db.session.refresh(operador)
    assert operador.check_password('pass12345')


def test_la_foto_no_viaja_en_cada_consulta(app, operador):
    operador.foto, operador.foto_mime = JPG, 'image/jpeg'
    db.session.commit()
    uid = operador.id
    db.session.expunge_all()
    assert 'foto' in inspect(db.session.get(Usuario, uid)).unloaded


def test_la_foto_viaja_en_el_respaldo(app, admin):
    admin.foto, admin.foto_mime = JPG, 'image/jpeg'
    db.session.commit()
    payload = json.loads(json.dumps(crear_backup(), default=_json_default))
    restaurar_backup(payload)
    assert Usuario.query.filter_by(username='adminuser').one().foto == JPG
