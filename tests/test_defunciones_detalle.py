"""Tarjeta «Datos de defunción» (solo lectura) en el detalle del folio."""

import pytest

from app.extensions import db
from app.models.defuncion_dato import DefuncionDato
from tests.conftest import make_folio


@pytest.fixture()
def tipo_def(tipo):
    tipo.captura_defuncion = True
    db.session.commit()
    return tipo


def _html(client, folio):
    resp = client.get(f'/folios/{folio.id}')
    assert resp.status_code == 200
    return resp.get_data(as_text=True)


def test_detalle_muestra_datos_defuncion(admin_client, tipo_def, operador):
    f = make_folio(tipo_def)
    db.session.add(DefuncionDato(folio_id=f.id, edad=45, pregunta14=1, user_id=operador.id))
    db.session.commit()
    html = _html(admin_client, f)
    assert 'id="datos-defuncion"' in html
    assert 'data-edad="45"' in html
    assert 'data-p14="1"' in html and 'El Embarazo' in html


def test_detalle_sin_tarjeta_si_tipo_sin_captura(admin_client, tipo):
    f = make_folio(tipo)
    db.session.commit()
    assert 'id="datos-defuncion"' not in _html(admin_client, f)


def test_detalle_pendiente_muestra_enlace_capturar(admin_client, tipo_def):
    f = make_folio(tipo_def)
    db.session.commit()
    html = _html(admin_client, f)
    assert 'Pendiente de captura' in html
    assert f'/defunciones/capturar?anio={f.anioCert}' in html


def test_detalle_nulo_sin_enlace_capturar(admin_client, tipo_def):
    f = make_folio(tipo_def, nulo=True)
    db.session.commit()
    html = _html(admin_client, f)
    assert 'id="datos-defuncion"' in html
    assert '/defunciones/capturar' not in html
    assert 'no admite datos de defunción' in html


def test_detalle_tipo_desactivado_muestra_datos_sin_enlace(admin_client, tipo_def, operador):
    f = make_folio(tipo_def)
    db.session.add(DefuncionDato(folio_id=f.id, edad=45, pregunta14=1, user_id=operador.id))
    tipo_def.captura_defuncion = False
    db.session.commit()
    html = _html(admin_client, f)
    assert 'data-edad="45"' in html
    assert '/defunciones/capturar' not in html
