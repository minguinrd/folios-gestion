"""Anular una devolución completa registrada por error (solo admin por defecto).

Borra sus registros de devolucion_folios y el encabezado, regresa los folios
a 'entregado' y deja un DELETE en auditoría. Todo o nada.
"""
from datetime import date

from app.extensions import db
from app.models.audit_log import AuditLog
from app.models.devolucion import Devolucion
from app.models.devolucion_folio import DevolucionFolio
from app.models.entrega_folio import EntregaFolio
from app.models.folio import Folio
from app.models.permiso_usuario import PermisoUsuario


def _devolver(folios, centro, user):
    """Devuelve `folios` en una sola devolución; retorna el id del encabezado."""
    enc = Devolucion(fecha=date(2026, 9, 28), centroId=centro.id, userId=user.id)
    db.session.add(enc)
    db.session.flush()
    for folio in folios:
        folio.estado = 'devuelto'
        db.session.add(DevolucionFolio(folio_id=folio.id, devolucionId=enc.id,
                                       fechaDevolucion=date(2026, 9, 28),
                                       centroId=centro.id, userId=user.id))
    db.session.commit()
    return enc.id


def _entregados(folio_entregado, centro, user, *numeros):
    """Más folios entregados al mismo centro, junto al del fixture."""
    folios = [folio_entregado]
    for n in numeros:
        f = Folio(rangoId=folio_entregado.rangoId, anioCert=folio_entregado.anioCert,
                  tipoCert_id=folio_entregado.tipoCert_id, folio=n, estado='entregado')
        db.session.add(f)
        db.session.flush()
        db.session.add(EntregaFolio(folio_id=f.id, fechaEntrega=date(2026, 9, 1),
                                    centroId=centro.id, userId=user.id))
        folios.append(f)
    db.session.commit()
    return folios


def test_admin_anula_la_devolucion_completa(admin_client, admin, centro, folio_entregado):
    folios = _entregados(folio_entregado, centro, admin, 9001, 9002)
    enc_id = _devolver(folios, centro, admin)

    resp = admin_client.post(f'/devoluciones/{enc_id}/anular')

    assert resp.headers['Location'].endswith('/devoluciones/'), 'vuelve al listado'
    assert db.session.get(Devolucion, enc_id) is None
    assert DevolucionFolio.query.count() == 0
    assert {db.session.get(Folio, f.id).estado for f in folios} == {'entregado'}
    log = AuditLog.query.filter_by(tabla='devoluciones', accion='DELETE').one()
    assert log.registro_id == enc_id
    assert sorted(log.datos_anteriores['folio_ids']) == sorted(f.id for f in folios)
    assert log.datos_anteriores['rangos'], 'el rastro guarda los rangos anulados'
    html = admin_client.get('/devoluciones/').get_data(as_text=True)
    assert '3 folios vuelven a estar entregados' in html


def test_no_anula_nada_si_un_folio_ya_no_esta_devuelto(
        admin_client, admin, centro, folio_entregado):
    folios = _entregados(folio_entregado, centro, admin, 9001)
    enc_id = _devolver(folios, centro, admin)
    folios[1].estado = 'perdido'
    db.session.commit()

    resp = admin_client.post(f'/devoluciones/{enc_id}/anular', follow_redirects=True)

    html = resp.get_data(as_text=True)
    assert 'no se puede anular' in html.lower() and '9001' in html
    assert db.session.get(Devolucion, enc_id) is not None
    assert DevolucionFolio.query.count() == 2
    assert db.session.get(Folio, folios[0].id).estado == 'devuelto', 'todo o nada'
    assert db.session.get(Folio, folios[1].id).estado == 'perdido'


def test_operador_no_puede_anular(auth_client, operador, centro, folio_entregado):
    enc_id = _devolver([folio_entregado], centro, operador)

    resp = auth_client.post(f'/devoluciones/{enc_id}/anular')

    assert resp.status_code in (302, 403)
    assert db.session.get(Devolucion, enc_id) is not None
    assert db.session.get(Folio, folio_entregado.id).estado == 'devuelto'


def test_operador_con_permiso_concedido_puede_anular(
        auth_client, operador, centro, folio_entregado):
    db.session.add(PermisoUsuario(user_id=operador.id, permiso='devoluciones.anular'))
    enc_id = _devolver([folio_entregado], centro, operador)

    auth_client.post(f'/devoluciones/{enc_id}/anular')

    assert db.session.get(Devolucion, enc_id) is None


def test_anular_es_solo_post(admin_client, admin, centro, folio_entregado):
    enc_id = _devolver([folio_entregado], centro, admin)
    assert admin_client.get(f'/devoluciones/{enc_id}/anular').status_code == 405


def test_boton_anular_en_el_detalle_de_la_devolucion(
        admin_client, admin, centro, folio_entregado):
    enc_id = _devolver([folio_entregado], centro, admin)
    html = admin_client.get(f'/devoluciones/{enc_id}').get_data(as_text=True)
    assert f'/devoluciones/{enc_id}/anular' in html
    html = admin_client.get(f'/folios/{folio_entregado.id}').get_data(as_text=True)
    assert '/anular' not in html, 'ya no se anula folio por folio'


def test_boton_anular_oculto_sin_permiso(auth_client, operador, centro, folio_entregado):
    enc_id = _devolver([folio_entregado], centro, operador)
    html = auth_client.get(f'/devoluciones/{enc_id}').get_data(as_text=True)
    assert '/anular' not in html
