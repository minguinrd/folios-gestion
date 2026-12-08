"""Anular una devolución registrada por error (solo admin por defecto).

Borra el registro de devolucion_folios, regresa el folio a 'entregado' y
deja rastro DELETE en auditoría.
"""
from datetime import date

from app.extensions import db
from app.models.audit_log import AuditLog
from app.models.devolucion_folio import DevolucionFolio
from app.models.folio import Folio
from app.models.permiso_usuario import PermisoUsuario


def _devolver(folio, centro, user):
    folio.estado = 'devuelto'
    dev = DevolucionFolio(folio_id=folio.id, fechaDevolucion=date(2026, 9, 28),
                          centroId=centro.id, userId=user.id)
    db.session.add(dev)
    db.session.commit()
    return dev.id


def test_admin_anula_devolucion_y_folio_vuelve_a_entregado(
        admin_client, admin, centro, folio_entregado):
    dev_id = _devolver(folio_entregado, centro, admin)

    resp = admin_client.post(f'/devoluciones/{dev_id}/anular',
                             follow_redirects=True)

    assert resp.status_code == 200
    assert 'anulada' in resp.get_data(as_text=True)
    assert db.session.get(DevolucionFolio, dev_id) is None
    assert db.session.get(Folio, folio_entregado.id).estado == 'entregado'
    log = AuditLog.query.filter_by(tabla='devolucion_folios',
                                   accion='DELETE').one()
    assert log.registro_id == dev_id


def test_operador_no_puede_anular(auth_client, operador, centro,
                                  folio_entregado):
    dev_id = _devolver(folio_entregado, centro, operador)

    resp = auth_client.post(f'/devoluciones/{dev_id}/anular')

    assert resp.status_code in (302, 403)
    assert db.session.get(DevolucionFolio, dev_id) is not None
    assert db.session.get(Folio, folio_entregado.id).estado == 'devuelto'


def test_operador_con_permiso_concedido_puede_anular(
        auth_client, operador, centro, folio_entregado):
    db.session.add(PermisoUsuario(user_id=operador.id,
                                  permiso='devoluciones.anular'))
    dev_id = _devolver(folio_entregado, centro, operador)

    auth_client.post(f'/devoluciones/{dev_id}/anular')

    assert db.session.get(DevolucionFolio, dev_id) is None


def test_no_anula_si_el_folio_ya_no_esta_devuelto(
        admin_client, admin, centro, folio_entregado):
    dev_id = _devolver(folio_entregado, centro, admin)
    folio_entregado.estado = 'perdido'
    db.session.commit()

    resp = admin_client.post(f'/devoluciones/{dev_id}/anular',
                             follow_redirects=True)

    assert 'no se puede anular' in resp.get_data(as_text=True).lower()
    assert db.session.get(DevolucionFolio, dev_id) is not None
    assert db.session.get(Folio, folio_entregado.id).estado == 'perdido'


def test_anular_es_solo_post(admin_client, admin, centro, folio_entregado):
    dev_id = _devolver(folio_entregado, centro, admin)
    assert admin_client.get(f'/devoluciones/{dev_id}/anular').status_code == 405


def test_boton_anular_visible_solo_con_permiso(
        admin_client, admin, centro, folio_entregado):
    dev_id = _devolver(folio_entregado, centro, admin)
    html = admin_client.get('/devoluciones/').get_data(as_text=True)
    assert f'/devoluciones/{dev_id}/anular' in html
