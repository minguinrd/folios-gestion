"""Importación Excel de edad / preguntas 14 y 22 (vista previa + confirmación)."""

import json
from io import BytesIO

import pytest
from openpyxl import load_workbook

from app.extensions import db
from app.models.audit_log import AuditLog
from app.models.defuncion_dato import DefuncionDato
from app.models.tipo_certificado import TipoCertificado
from tests.conftest import make_folio
from tests.test_importar_folios import make_xlsx

HEADERS = ['folio', 'edad', 'pregunta14', 'pregunta22', 'anio', 'tipo']


@pytest.fixture()
def tipo_def(tipo):
    tipo.captura_defuncion = True
    db.session.commit()
    return tipo


def previa(client, rows, headers=HEADERS):
    resp = client.post('/defunciones/importar',
                       data={'archivo': (make_xlsx(headers, rows), 'd.xlsx')},
                       content_type='multipart/form-data')
    assert resp.status_code == 200
    return resp.get_data(as_text=True)


def payload_de(html):
    import html as h
    import re
    m = re.search(r'name="payload" value="([^"]*)"', html)
    return json.loads(h.unescape(m.group(1))) if m else None


def confirmar(client, payload):
    return client.post('/defunciones/importar/confirmar',
                       data={'payload': json.dumps(payload)}, follow_redirects=True)


def test_plantilla_headers(admin_client, tipo_def):
    resp = admin_client.get('/defunciones/plantilla')
    ws = load_workbook(BytesIO(resp.data)).active
    assert [c.value for c in ws[1]] == HEADERS
    assert ws['F2'].value == 'Defunciones'


def test_preview_nuevo_y_sobrescribe(admin_client, tipo_def, admin):
    f1 = make_folio(tipo_def, numero=1, rangoId=1)
    f2 = make_folio(tipo_def, numero=2, rangoId=1)
    db.session.add(DefuncionDato(folio_id=f2.id, edad=30, pregunta14=5, user_id=admin.id))
    db.session.commit()
    html = previa(admin_client, [[1, 45, 1, 6], [2, 40, 5, 6]])
    assert 'Nuevo' in html and 'Sobrescribe' in html
    assert payload_de(html) == [{'id': f1.id, 'edad': 45, 'p14': 1, 'p22': 6},
                                {'id': f2.id, 'edad': 40, 'p14': 5, 'p22': 6}]


def test_preview_sin_cambios_fuera_del_payload(admin_client, tipo_def, admin):
    f = make_folio(tipo_def, numero=1)
    db.session.add(DefuncionDato(folio_id=f.id, edad=30, pregunta14=5, pregunta22=6, user_id=admin.id))
    db.session.commit()
    html = previa(admin_client, [[1, 30, 5, 6]])
    assert 'Sin cambios' in html
    assert payload_de(html) is None


def test_preview_folio_nulo_error(admin_client, tipo_def):
    make_folio(tipo_def, numero=1, nulo=True)
    db.session.commit()
    html = previa(admin_client, [[1, 45, 1, 6]])
    assert 'Folio nulo' in html
    assert payload_de(html) is None


def test_preview_tipo_sin_captura(admin_client, tipo):
    make_folio(tipo, numero=1)
    db.session.commit()
    assert 'Tipo sin captura' in previa(admin_client, [[1, 45, 1, 6]])


def test_preview_ambiguo(admin_client, tipo_def):
    make_folio(tipo_def, 2025, 1, rangoId=1)
    make_folio(tipo_def, 2026, 1, rangoId=2)
    db.session.commit()
    html = previa(admin_client, [[1, 45, 1, 6]])
    assert 'Ambiguo: indique año y tipo' in html
    assert payload_de(html) is None


def test_preview_edad_y_p14_invalidos(admin_client, tipo_def):
    make_folio(tipo_def, numero=1)
    make_folio(tipo_def, numero=2)
    db.session.commit()
    html = previa(admin_client, [[1, '45 años', 1, 6], [2, 45, 'quizás', 6]])
    assert 'Edad inválida' in html and 'Pregunta 14 inválida' in html


def test_preview_con_anio_y_tipo(admin_client, tipo_def):
    make_folio(tipo_def, 2025, 1, rangoId=1)
    f = make_folio(tipo_def, 2026, 1, rangoId=2)
    db.session.commit()
    html = previa(admin_client, [[1, 45, 1, 6, 2026, 'Defunciones']])
    assert payload_de(html) == [{'id': f.id, 'edad': 45, 'p14': 1, 'p22': 6}]


def test_confirm_guarda_y_audita(admin_client, tipo_def):
    f = make_folio(tipo_def, numero=1)
    db.session.commit()
    html = confirmar(admin_client, [{'id': f.id, 'edad': 45, 'p14': 1, 'p22': 6}]).get_data(as_text=True)
    assert '1 registro guardado' in html
    d = DefuncionDato.query.one()
    assert (d.edad, d.pregunta14) == (45, 1)
    assert AuditLog.query.filter_by(tabla='defuncion_datos').count() == 1


def test_confirm_folio_vuelto_nulo_se_omite(admin_client, tipo_def):
    f = make_folio(tipo_def, numero=1)
    db.session.commit()
    payload = payload_de(previa(admin_client, [[1, 45, 1, 6]]))
    f.nulo = True
    db.session.commit()
    html = confirmar(admin_client, payload).get_data(as_text=True)
    assert DefuncionDato.query.count() == 0
    assert '1 omitido' in html


@pytest.mark.parametrize('malo', [
    [{'id': 1, 'edad': 999, 'p14': 1, 'p22': 6}],
    [{'id': 1, 'edad': 45, 'p14': 'x', 'p22': 6}],
    [{'id': 1, 'edad': 45}],
    [{'id': 1, 'edad': 45, 'p14': 1}],
    [{'id': 1, 'edad': 45, 'p14': 1, 'p22': 10}],
    [{'id': 1, 'edad': 45, 'p14': 1, 'p22': 6}, {'id': 1, 'edad': 46, 'p14': 1, 'p22': 6}],
    [],
    'no-es-lista',
])
def test_confirm_payload_manipulado(admin_client, tipo_def, malo):
    make_folio(tipo_def, numero=1)
    db.session.commit()
    html = confirmar(admin_client, malo).get_data(as_text=True)
    assert 'Datos de importación inválidos' in html
    assert DefuncionDato.query.count() == 0


def test_confirm_id_de_tipo_sin_captura_omitido(admin_client, tipo_def):
    otro = TipoCertificado(name='Nacimientos')
    db.session.add(otro)
    db.session.flush()
    f = make_folio(otro, numero=1)
    db.session.commit()
    html = confirmar(admin_client, [{'id': f.id, 'edad': 45, 'p14': 1, 'p22': 6}]).get_data(as_text=True)
    assert DefuncionDato.query.count() == 0
    assert '1 omitido' in html


def test_importar_requiere_permiso(client, operador, tipo_def):
    """Con solo `capturar` el módulo abre pero importar vuelve al listado."""
    from app.models.permiso_usuario import PermisoUsuario
    db.session.add(PermisoUsuario(user_id=operador.id, permiso='defunciones.capturar'))
    db.session.commit()
    client.post('/auth/login', data={'username': operador.username, 'password': 'pass12345'})
    resp = client.get('/defunciones/importar')
    assert resp.status_code == 302
    assert resp.headers['Location'].endswith('/defunciones/')


def test_preview_sin_tipo_ignora_tipos_sin_captura(admin_client, tipo_def):
    """Sin columna tipo, un 1000 de Nacimientos no vuelve ambiguo el de Defunciones."""
    otro = TipoCertificado(name='Nacimientos')
    db.session.add(otro)
    db.session.flush()
    make_folio(otro, 2026, 1000, rangoId=2)
    f = make_folio(tipo_def, 2026, 1000, rangoId=1)
    db.session.commit()
    html = previa(admin_client, [[1000, 45, 1, 6]], headers=['folio', 'edad', 'pregunta14', 'pregunta22'])
    assert payload_de(html) == [{'id': f.id, 'edad': 45, 'p14': 1, 'p22': 6}]


def test_preview_tipo_explicito_sin_captura_sigue_avisando(admin_client, tipo_def):
    otro = TipoCertificado(name='Nacimientos')
    db.session.add(otro)
    db.session.flush()
    make_folio(otro, 2026, 1000, rangoId=2)
    db.session.commit()
    assert 'Tipo sin captura' in previa(admin_client, [[1000, 45, 1, 6, 2026, 'Nacimientos']])


def test_preview_acepta_texto_de_la_opcion_y_muestra_la_etiqueta(admin_client, tipo_def):
    f = make_folio(tipo_def, numero=1)
    html = previa(admin_client, [[1, 45, 'El Parto', 6]])
    assert payload_de(html) == [{'id': f.id, 'edad': 45, 'p14': 2, 'p22': 6}]
    assert 'El Parto' in html


def test_preview_p22_invalida_y_texto_de_la_opcion(admin_client, tipo_def):
    f = make_folio(tipo_def, numero=1)
    make_folio(tipo_def, numero=2)
    db.session.commit()
    html = previa(admin_client, [[1, 45, 1, 'Homicidio'], [2, 45, 1, 10]])
    assert 'Pregunta 22 inválida' in html and 'Homicidio' in html
    assert payload_de(html) == [{'id': f.id, 'edad': 45, 'p14': 1, 'p22': 4}]
