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
    (45, 45), (45.0, 45), (' 45 ', 45), ('45', 45), (10, 10), (49, 49),
])
def test_parsear_edad_ok(valor, esperado):
    assert parsear_edad(valor) == esperado


@pytest.mark.parametrize('valor', [-1, 0, 9, 50, 130, 131, '9', '50', '45 años', 45.5, None, '', True])
def test_parsear_edad_invalida(valor):
    with pytest.raises(ValueError, match='Edad inválida'):
        parsear_edad(valor)


@pytest.mark.parametrize('valor, esperado', [
    (1, 1), ('1', 1), (6, 6), ('6', 6), (3.0, 3), (' 2 ', 2),
    ('El Embarazo', 1), ('el parto', 2), ('EL PARTO.', 2), ('3. Puerperio (0 a 42 días después del parto o aborto)', 3),
    ('Puerperio (0 a 42 dias despues del parto o aborto)', 3),
    ('Los 43 días a 11 meses después del parto o aborto', 4),
    ('No estuvo embarazada durante los 11 meses previos a la muerte', 5),
    ('ignorado', 6), ('6) Ignorado', 6),
])
def test_parsear_p14_ok(valor, esperado):
    assert parsear_p14(valor) == esperado


@pytest.mark.parametrize('valor', ['quizás', None, '', 0, 8, '0', '8', True, False, 'Sí', 'No', 2.5, 'Puerperio'])
def test_parsear_p14_invalida(valor):
    with pytest.raises(ValueError, match='Pregunta 14 inválida'):
        parsear_p14(valor)


def test_guardar_crea_y_audita(app, tipo_def, operador):
    folio = make_folio(tipo_def)
    assert guardar(folio, 45, 1, 6, operador.id) == 'INSERT'
    db.session.commit()
    d = DefuncionDato.query.one()
    assert (d.folio_id, d.edad, d.pregunta14, d.user_id) == (folio.id, 45, 1, operador.id)
    log = AuditLog.query.filter_by(tabla='defuncion_datos').one()
    assert log.accion == 'INSERT'


def test_guardar_actualiza(app, tipo_def, operador, admin):
    folio = make_folio(tipo_def)
    guardar(folio, 45, 1, 6, operador.id)
    db.session.commit()
    assert guardar(folio, 46, 5, 6, admin.id) == 'UPDATE'
    db.session.commit()
    d = DefuncionDato.query.one()
    assert (d.edad, d.pregunta14, d.user_id) == (46, 5, admin.id)
    assert AuditLog.query.filter_by(tabla='defuncion_datos', accion='UPDATE').count() == 1


def test_guardar_sin_cambios_no_audita(app, tipo_def, operador):
    folio = make_folio(tipo_def)
    guardar(folio, 45, 1, 6, operador.id)
    db.session.commit()
    assert guardar(folio, 45, 1, 6, operador.id) == 'SIN_CAMBIOS'
    db.session.commit()
    assert AuditLog.query.filter_by(tabla='defuncion_datos').count() == 1


def test_guardar_folio_nulo_rechaza(app, tipo_def, operador):
    folio = make_folio(tipo_def, nulo=True)
    with pytest.raises(CapturaError, match='Folio nulo'):
        guardar(folio, 45, 1, 6, operador.id)
    db.session.commit()
    assert DefuncionDato.query.count() == 0


def test_guardar_tipo_sin_captura_rechaza(app, operador):
    t = TipoCertificado(name='Nacimientos')
    db.session.add(t)
    db.session.flush()
    folio = make_folio(t)
    with pytest.raises(CapturaError, match='no admite datos de defunción'):
        guardar(folio, 45, 1, 6, operador.id)
    assert DefuncionDato.query.count() == 0


def test_estado_cambio(app, tipo_def, operador):
    folio = make_folio(tipo_def)
    assert estado_cambio(folio, 45, 1, 6) == 'Nuevo'
    guardar(folio, 45, 1, 6, operador.id)
    db.session.commit()
    assert estado_cambio(folio, 45, 1, 6) == 'Sin cambios'
    assert estado_cambio(folio, 45, 5, 6) == 'Sobrescribe'


def test_auditoria_etiqueta_defuncion(app, tipo_def, operador):
    from app.services.audit import describir_logs
    folio = make_folio(tipo_def, numero=1234)
    guardar(folio, 45, 1, 6, operador.id)
    db.session.commit()
    log = AuditLog.query.filter_by(tabla='defuncion_datos').one()
    assert 'Folio 1234' in str(describir_logs([log]))
