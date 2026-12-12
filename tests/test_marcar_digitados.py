"""Marcar Digitados en lote (Estados): solo folios devueltos, no nulos y sin digitar."""
from datetime import date

from app.extensions import db
from app.models.audit_log import AuditLog
from app.models.entrega_folio import EntregaFolio
from app.models.folio import Folio
from tests.conftest import make_folio, make_user


def _folios(tipo, centro, operador):
    """1: devuelto sin digitar · 2: devuelto digitado · 3: devuelto nulo ·
    4: entregado · 5: devuelto de otro año. Todos entregados a `centro`."""
    datos = [(8001, 'devuelto', False, False, 2026), (8002, 'devuelto', True, False, 2026),
             (8003, 'devuelto', False, True, 2026), (8004, 'entregado', False, False, 2026),
             (8005, 'devuelto', False, False, 2025)]
    folios = []
    for k, (num, estado, dig, nulo, anio) in enumerate(datos):
        f = make_folio(tipo, anio=anio, numero=num, rangoId=60 + k, estado=estado)
        f.digitado, f.nulo = dig, nulo
        db.session.add(EntregaFolio(folio_id=f.id, fechaEntrega=date(anio, 1, 5),
                                    centroId=centro.id, userId=operador.id))
        folios.append(f)
    db.session.commit()
    return folios


def test_api_lista_solo_devueltos_no_nulos_sin_digitar(auth_client, tipo, centro, operador):
    f = _folios(tipo, centro, operador)
    resp = auth_client.get(f'/folios/api/devueltos-sin-digitar?centroId={centro.id}'
                           f'&tipoCert={tipo.id}&anioCert=2026')
    assert resp.status_code == 200
    datos = resp.get_json()
    assert [i['id'] for i in datos['folios']] == [f[0].id]
    assert datos['folios'][0] == {'id': f[0].id, 'folio': 8001, 'anio': 2026, 'tipo': tipo.name}
    assert datos['truncado'] is False
    # Año vacío = todos los años.
    resp = auth_client.get(f'/folios/api/devueltos-sin-digitar?centroId={centro.id}&anioCert=')
    assert [i['folio'] for i in resp.get_json()['folios']] == [8005, 8001]  # tipo, año, número


def test_marcar_digitados_solo_toca_elegibles_y_audita(auth_client, tipo, centro, operador):
    f = _folios(tipo, centro, operador)
    resp = auth_client.post('/folios/marcar-digitados',
                            json={'folio_ids': [x.id for x in f]})
    assert resp.status_code == 200
    assert resp.get_json()['success'] is True
    estado = {x.folio: (db.session.get(Folio, x.id).digitado, db.session.get(Folio, x.id).nulo) for x in f}
    assert estado == {8001: (True, False), 8002: (True, False), 8003: (False, True),
                      8004: (False, False), 8005: (True, False)}
    assert AuditLog.query.filter_by(tabla='folios', accion='UPDATE').count() == 2
    assert '2 folios' in resp.get_json()['message']


def test_marcar_digitados_valida_cuerpo(auth_client, app):
    for cuerpo in (None, {}, {'folio_ids': []}, {'folio_ids': ['x']},
                   {'folio_ids': list(range(1, 1002))}):
        resp = auth_client.post('/folios/marcar-digitados', json=cuerpo)
        assert resp.status_code == 400


def test_marcar_digitados_exige_permiso(app, client, tipo, centro, operador):
    f = _folios(tipo, centro, operador)
    make_user('lectura', 'lectura')
    client.post('/auth/login', data={'username': 'lectura', 'password': 'pass12345'})
    assert client.get('/folios/api/devueltos-sin-digitar').status_code == 403
    assert client.post('/folios/marcar-digitados', json={'folio_ids': [f[0].id]}).status_code == 403
    assert db.session.get(Folio, f[0].id).digitado is False
    assert 'data-marcar-digitados' not in client.get('/folios/').get_data(as_text=True)


def test_boton_marcar_digitados_en_el_listado(auth_client, app):
    assert 'data-marcar-digitados' in auth_client.get('/folios/').get_data(as_text=True)
