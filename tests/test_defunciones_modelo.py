"""Modelo DefuncionDato, bandera captura_defuncion por tipo y respaldo."""

import pytest
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models.tipo_certificado import TipoCertificado
from tests.conftest import make_folio


def _dato(folio, user, **kw):
    from app.models.defuncion_dato import DefuncionDato
    d = DefuncionDato(folio_id=folio.id, user_id=user.id, **kw)
    db.session.add(d)
    return d


def test_tipo_captura_defuncion_default_false(app):
    t = TipoCertificado(name='X')
    db.session.add(t)
    db.session.commit()
    assert t.captura_defuncion is False


def test_defuncion_dato_unico_por_folio(app, tipo, operador):
    folio = make_folio(tipo)
    _dato(folio, operador, edad=40, pregunta14=True)
    db.session.commit()
    _dato(folio, operador, edad=41, pregunta14=False)
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


@pytest.mark.parametrize('edad', [-1, 131])
def test_defuncion_edad_check_rechaza(app, tipo, operador, edad):
    folio = make_folio(tipo)
    _dato(folio, operador, edad=edad, pregunta14=True)
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


@pytest.mark.parametrize('edad', [0, 130])
def test_defuncion_edad_check_acepta_limites(app, tipo, operador, edad):
    folio = make_folio(tipo)
    _dato(folio, operador, edad=edad, pregunta14=False)
    db.session.commit()


def test_folio_defuncion_relacion(app, tipo, operador):
    folio = make_folio(tipo)
    _dato(folio, operador, edad=45, pregunta14=True)
    db.session.commit()
    assert folio.defuncion.edad == 45
    assert folio.defuncion.folio is folio
    assert folio.defuncion.usuario.id == operador.id


def test_tablas_orden_incluye_defuncion_datos():
    from app.services.backup import TABLAS_ORDEN
    i = TABLAS_ORDEN.index('defuncion_datos')
    assert i > TABLAS_ORDEN.index('folios')
    assert i > TABLAS_ORDEN.index('usuarios')
    assert i < TABLAS_ORDEN.index('audit_logs')


def test_certificados_edit_guarda_captura(admin_client, tipo):
    resp = admin_client.post(f'/certificados/{tipo.id}/edit', data={
        'name': tipo.name, 'descripcion': '', 'color': '#0D6EFD',
        'activo': 'y', 'captura_defuncion': 'y',
    })
    assert resp.status_code == 302
    db.session.refresh(tipo)
    assert tipo.captura_defuncion is True


def test_certificados_create_guarda_captura(admin_client):
    resp = admin_client.post('/certificados/create', data={
        'name': 'Nuevo', 'descripcion': '', 'color': '#0D6EFD',
        'activo': 'y', 'captura_defuncion': 'y',
    })
    assert resp.status_code == 302
    assert TipoCertificado.query.filter_by(name='Nuevo').one().captura_defuncion is True
