"""Anular una entrega completa registrada por error (solo admin por defecto).

Espejo de anular devolución: borra sus registros de entrega_folios y el
encabezado, regresa los folios a 'disponible' (o 'devuelto_vacio' si ya
tuvieron una devolución en blanco) y deja un DELETE en auditoría. Todo o nada.
"""
from datetime import date

from app.extensions import db
from app.models.audit_log import AuditLog
from app.models.devolucion import Devolucion
from app.models.devolucion_folio import DevolucionFolio
from app.models.devolucion_vacia import DevolucionVacia
from app.models.entrega import Entrega
from app.models.entrega_folio import EntregaFolio
from app.models.folio import Folio
from app.models.permiso_usuario import PermisoUsuario


def _mas_folios(folio_entregado, *numeros):
    """Más folios en la misma entrega del fixture; retorna (id del encabezado, folios)."""
    original = EntregaFolio.query.filter_by(folio_id=folio_entregado.id).one()
    folios = [folio_entregado]
    for n in numeros:
        f = Folio(rangoId=folio_entregado.rangoId, anioCert=folio_entregado.anioCert,
                  tipoCert_id=folio_entregado.tipoCert_id, folio=n, estado='entregado')
        db.session.add(f)
        db.session.flush()
        db.session.add(EntregaFolio(folio_id=f.id, entregaId=original.entregaId,
                                    fechaEntrega=original.fechaEntrega,
                                    centroId=original.centroId, userId=original.userId))
        folios.append(f)
    db.session.commit()
    return original.entregaId, folios


def test_admin_anula_la_entrega_completa(admin_client, folio_entregado):
    enc_id, folios = _mas_folios(folio_entregado, 9001, 9002)

    resp = admin_client.post(f'/entregas/{enc_id}/anular')

    assert resp.headers['Location'].endswith('/entregas/'), 'vuelve al listado'
    assert db.session.get(Entrega, enc_id) is None
    assert EntregaFolio.query.count() == 0
    assert {db.session.get(Folio, f.id).estado for f in folios} == {'disponible'}
    log = AuditLog.query.filter_by(tabla='entregas', accion='DELETE').one()
    assert log.registro_id == enc_id
    assert sorted(log.datos_anteriores['folio_ids']) == sorted(f.id for f in folios)
    assert log.datos_anteriores['rangos'], 'el rastro guarda los rangos anulados'
    html = admin_client.get('/entregas/').get_data(as_text=True)
    assert '3 folios vuelven a su estado anterior' in html


def test_folio_con_devolucion_en_blanco_vuelve_a_devuelto_vacio(
        admin_client, admin, centro, folio_entregado):
    db.session.add(DevolucionVacia(folio_id=folio_entregado.id, centroId=centro.id,
                                   fechaEntrega=date(2026, 8, 1), entregadoPorId=admin.id,
                                   fechaDevolucion=date(2026, 8, 15), userId=admin.id))
    db.session.commit()
    enc_id = EntregaFolio.query.one().entregaId

    admin_client.post(f'/entregas/{enc_id}/anular')

    assert db.session.get(Folio, folio_entregado.id).estado == 'devuelto_vacio'


def test_no_anula_nada_si_un_folio_ya_fue_devuelto(
        admin_client, admin, centro, folio_entregado):
    enc_id, folios = _mas_folios(folio_entregado, 9001)
    dev = Devolucion(fecha=date(2026, 9, 28), centroId=centro.id, userId=admin.id)
    db.session.add(dev)
    db.session.flush()
    db.session.add(DevolucionFolio(folio_id=folios[1].id, devolucionId=dev.id,
                                   fechaDevolucion=date(2026, 9, 28),
                                   centroId=centro.id, userId=admin.id))
    folios[1].estado = 'devuelto'
    db.session.commit()

    resp = admin_client.post(f'/entregas/{enc_id}/anular', follow_redirects=True)

    html = resp.get_data(as_text=True)
    assert 'no se puede anular' in html.lower() and '9001' in html
    assert db.session.get(Entrega, enc_id) is not None
    assert EntregaFolio.query.count() == 2
    assert db.session.get(Folio, folios[0].id).estado == 'entregado', 'todo o nada'


def test_operador_no_puede_anular(auth_client, folio_entregado):
    enc_id = EntregaFolio.query.one().entregaId

    resp = auth_client.post(f'/entregas/{enc_id}/anular')

    assert resp.status_code in (302, 403)
    assert db.session.get(Entrega, enc_id) is not None
    assert db.session.get(Folio, folio_entregado.id).estado == 'entregado'


def test_operador_con_permiso_concedido_puede_anular(auth_client, operador, folio_entregado):
    db.session.add(PermisoUsuario(user_id=operador.id, permiso='entregas.anular'))
    db.session.commit()
    enc_id = EntregaFolio.query.one().entregaId

    auth_client.post(f'/entregas/{enc_id}/anular')

    assert db.session.get(Entrega, enc_id) is None


def test_anular_es_solo_post(admin_client, folio_entregado):
    enc_id = EntregaFolio.query.one().entregaId
    assert admin_client.get(f'/entregas/{enc_id}/anular').status_code == 405


def test_boton_anular_en_el_detalle_de_la_entrega(admin_client, folio_entregado):
    enc_id = EntregaFolio.query.one().entregaId
    html = admin_client.get(f'/entregas/{enc_id}').get_data(as_text=True)
    assert f'/entregas/{enc_id}/anular' in html


def test_boton_anular_oculto_sin_permiso(auth_client, folio_entregado):
    enc_id = EntregaFolio.query.one().entregaId
    html = auth_client.get(f'/entregas/{enc_id}').get_data(as_text=True)
    assert '/anular' not in html
