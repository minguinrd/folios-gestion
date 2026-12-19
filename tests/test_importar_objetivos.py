"""Importar la existencia objetivo de los centros desde .xlsx (centro · tipo · cantidad)."""

import json
import re
from html import unescape
from io import BytesIO

from openpyxl import load_workbook

from app.extensions import db
from app.models.audit_log import AuditLog
from app.models.centro import Centro
from app.models.centro_objetivo import CentroObjetivo
from tests.test_importar_centros import make_xlsx

HEADERS = ['centro', 'tipo', 'cantidad']


def _previa(client, rows):
    return client.post('/centros/objetivos/importar',
                       data={'archivo': (make_xlsx(HEADERS, rows), 'o.xlsx')},
                       content_type='multipart/form-data')


def _payload(html):
    return unescape(re.search(r'name="payload" value="([^"]*)"', html).group(1))


def _objetivo(centro, tipo, cantidad, admin):
    db.session.add(CentroObjetivo(centroId=centro.id, tipoCert_id=tipo.id,
                                  cantidad=cantidad, userId=admin.id))
    db.session.commit()


def test_requiere_permiso_de_gestion(auth_client):
    assert auth_client.get('/centros/objetivos/importar').status_code == 302
    assert auth_client.get('/centros/objetivos/plantilla').status_code == 302


def test_plantilla_prellenada_con_objetivos_actuales(admin_client, admin, centro, tipo):
    _objetivo(centro, tipo, 40, admin)
    wb = load_workbook(BytesIO(admin_client.get('/centros/objetivos/plantilla').data))
    filas = [[c.value for c in r] for r in wb.active.iter_rows()]
    assert filas == [HEADERS, [centro.name, tipo.name, 40]]


def test_importa_crea_actualiza_y_vuelve_a_automatico(admin_client, admin, centro, tipo):
    otro = Centro(name='Centro Dos', telefono='1', direccion='x', activo=True)
    tercero = Centro(name='Centro Tres', telefono='1', direccion='x', activo=True)
    db.session.add_all([otro, tercero])
    db.session.commit()
    _objetivo(otro, tipo, 10, admin)
    _objetivo(tercero, tipo, 7, admin)

    resp = _previa(admin_client, [
        ['centro de prueba', 'DEFUNCIONES', 25],   # nuevo; nombres sin distinguir mayúsculas
        ['Centro Dos', 'Defunciones', 30],         # actualiza 10 → 30
        ['Centro Tres', 'Defunciones', None],      # vacío → automático (borra)
    ])
    html = resp.get_data(as_text=True)
    assert '<strong>3</strong> fila(s) válida(s)' in html
    assert CentroObjetivo.query.count() == 2, 'la vista previa no escribe'

    resp = admin_client.post('/centros/objetivos/importar/confirmar',
                             data={'payload': _payload(html)}, follow_redirects=True)
    assert '3 objetivos actualizados' in resp.get_data(as_text=True)
    obj = {o.centroId: o.cantidad for o in CentroObjetivo.query}
    assert obj == {centro.id: 25, otro.id: 30}
    acciones = sorted(a.accion for a in AuditLog.query.filter_by(tabla='centro_objetivos'))
    assert acciones == ['DELETE', 'INSERT', 'UPDATE']


def test_filas_invalidas_no_entran_al_payload(admin_client, centro, tipo):
    html = _previa(admin_client, [
        ['No existe', 'Defunciones', 5],
        [centro.name, 'Otro tipo', 5],
        [centro.name, tipo.name, -1],
        [centro.name, tipo.name, 'diez'],
        [centro.name, tipo.name, 8],
        [centro.name, tipo.name, 9],               # repetido
    ]).get_data(as_text=True)
    assert 'Centro desconocido o inactivo: No existe.' in html
    assert 'Tipo desconocido o inactivo: Otro tipo.' in html
    assert html.count('Cantidad inválida') == 2
    assert 'Centro y tipo repetidos en el archivo.' in html
    assert json.loads(_payload(html)) == [
        {'centroId': centro.id, 'tipoId': tipo.id, 'cantidad': 8}]


def test_confirmar_rechaza_payload_manipulado(admin_client, centro, tipo):
    for malo in ('no-json', '[]', json.dumps([{'centroId': centro.id, 'tipoId': tipo.id,
                                                'cantidad': -5}])):
        resp = admin_client.post('/centros/objetivos/importar/confirmar',
                                 data={'payload': malo}, follow_redirects=True)
        assert 'Datos de importación inválidos' in resp.get_data(as_text=True)
    assert CentroObjetivo.query.count() == 0


def test_confirmar_omite_centro_desactivado_tras_la_previa(admin_client, centro, tipo):
    html = _previa(admin_client, [[centro.name, tipo.name, 5]]).get_data(as_text=True)
    centro.activo = False
    db.session.commit()
    resp = admin_client.post('/centros/objetivos/importar/confirmar',
                             data={'payload': _payload(html)}, follow_redirects=True)
    assert '1 fila omitida' in resp.get_data(as_text=True)
    assert CentroObjetivo.query.count() == 0


def test_boton_en_el_listado_de_centros(admin_client):
    html = admin_client.get('/centros/').get_data(as_text=True)
    assert '/centros/objetivos/importar' in html and 'Importar objetivos' in html
