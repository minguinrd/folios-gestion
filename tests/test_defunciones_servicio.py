"""Reglas de captura de datos de defunción (app/services/defunciones.py)."""

import pytest

from app.extensions import db
from app.models.audit_log import AuditLog
from app.models.defuncion_dato import DefuncionDato
from app.models.tipo_certificado import TipoCertificado
from app.services.defunciones import (
    CapturaError, estado_cambio, guardar, parsear_edad, parsear_p14,
)
from tests.conftest import make_folio


@pytest.fixture(autouse=True)
def _request(app):
    # log_audit lee request.remote_addr.
    with app.test_request_context():
        yield


@pytest.fixture()
def tipo_def(tipo):
    tipo.captura_defuncion = True
    db.session.commit()
    return tipo


@pytest.mark.parametrize('valor, esperado', [
    (45, 45), (45.0, 45), (' 45 ', 45), ('45', 45), (0, 0), (130, 130),
])
def test_parsear_edad_ok(valor, esperado):
    assert parsear_edad(valor) == esperado


@pytest.mark.parametrize('valor', [-1, 131, '45 años', 45.5, None, '', True])
def test_parsear_edad_invalida(valor):
    with pytest.raises(ValueError, match='Edad inválida'):
        parsear_edad(valor)


@pytest.mark.parametrize('valor, esperado', [
    ('Sí', True), ('SI', True), ('si', True), ('S', True), (1, True), ('1', True),
    (True, True), ('true', True),
    ('No', False), ('NO', False), ('n', False), (0, False), ('0', False),
    (False, False), ('false', False),
])
def test_parsear_p14_ok(valor, esperado):
    assert parsear_p14(valor) is esperado


@pytest.mark.parametrize('valor', ['quizás', None, '', 2])
def test_parsear_p14_invalida(valor):
    with pytest.raises(ValueError, match='Pregunta 14 inválida'):
        parsear_p14(valor)


def test_guardar_crea_y_audita(app, tipo_def, operador):
    folio = make_folio(tipo_def)
    assert guardar(folio, 45, True, operador.id) == 'INSERT'
    db.session.commit()
    d = DefuncionDato.query.one()
    assert (d.folio_id, d.edad, d.pregunta14, d.user_id) == (folio.id, 45, True, operador.id)
    log = AuditLog.query.filter_by(tabla='defuncion_datos').one()
    assert log.accion == 'INSERT'


def test_guardar_actualiza(app, tipo_def, operador, admin):
    folio = make_folio(tipo_def)
    guardar(folio, 45, True, operador.id)
    db.session.commit()
    assert guardar(folio, 46, False, admin.id) == 'UPDATE'
    db.session.commit()
    d = DefuncionDato.query.one()
    assert (d.edad, d.pregunta14, d.user_id) == (46, False, admin.id)
    assert AuditLog.query.filter_by(tabla='defuncion_datos', accion='UPDATE').count() == 1


def test_guardar_sin_cambios_no_audita(app, tipo_def, operador):
    folio = make_folio(tipo_def)
    guardar(folio, 45, True, operador.id)
    db.session.commit()
    assert guardar(folio, 45, True, operador.id) == 'SIN_CAMBIOS'
    db.session.commit()
    assert AuditLog.query.filter_by(tabla='defuncion_datos').count() == 1


def test_guardar_folio_nulo_rechaza(app, tipo_def, operador):
    folio = make_folio(tipo_def, nulo=True)
    with pytest.raises(CapturaError, match='Folio nulo'):
        guardar(folio, 45, True, operador.id)
    db.session.commit()
    assert DefuncionDato.query.count() == 0


def test_guardar_tipo_sin_captura_rechaza(app, operador):
    t = TipoCertificado(name='Nacimientos')
    db.session.add(t)
    db.session.flush()
    folio = make_folio(t)
    with pytest.raises(CapturaError, match='no admite datos de defunción'):
        guardar(folio, 45, True, operador.id)
    assert DefuncionDato.query.count() == 0


def test_estado_cambio(app, tipo_def, operador):
    folio = make_folio(tipo_def)
    assert estado_cambio(folio, 45, True) == 'Nuevo'
    guardar(folio, 45, True, operador.id)
    db.session.commit()
    assert estado_cambio(folio, 45, True) == 'Sin cambios'
    assert estado_cambio(folio, 45, False) == 'Sobrescribe'


def test_auditoria_etiqueta_defuncion(app, tipo_def, operador):
    from app.services.audit import describir_logs
    folio = make_folio(tipo_def, numero=1234)
    guardar(folio, 45, True, operador.id)
    db.session.commit()
    log = AuditLog.query.filter_by(tabla='defuncion_datos').one()
    assert 'Folio 1234' in str(describir_logs([log]))
