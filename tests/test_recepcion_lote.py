"""Nueva recepción estilo factura: varios rangos (renglones) en un solo envío, todo o nada."""
from datetime import date

from app.extensions import db
from app.models.folio import Folio
from app.models.recepcion_folio import RecepcionFolio
from app.models.tipo_certificado import TipoCertificado
from tests.conftest import datos_recepcion

HOY = date.today().strftime('%d/%m/%Y')


def _otro_tipo():
    t = TipoCertificado(name='Nacimientos', color='#198754', activo=True)
    db.session.add(t)
    db.session.commit()
    return t


def _existente(tipo, admin, ini=100, fin=199):
    db.session.add(RecepcionFolio(fecha=date(2026, 1, 1), anioCert=2026, tipoCert_id=tipo.id,
                                  folioInicial=ini, folioFinal=fin, rangoId=1, userId=admin.id))
    db.session.commit()


def test_dos_renglones_crean_dos_recepciones(admin_client, tipo):
    otro = _otro_tipo()
    resp = admin_client.post('/recepcion/create', data=datos_recepcion(
        HOY, (tipo.id, 2026, 100, 109), (otro.id, 2026, 1, 5)), follow_redirects=True)
    assert RecepcionFolio.query.count() == 2
    assert Folio.query.count() == 15
    assert '15 folios en 2 rangos' in resp.get_data(as_text=True)


def test_renglones_que_se_cruzan_no_guardan_nada(admin_client, tipo):
    resp = admin_client.post('/recepcion/create', data=datos_recepcion(
        HOY, (tipo.id, 2026, 100, 120), (tipo.id, 2026, 110, 130)))
    assert resp.status_code == 200
    assert 'Se cruza con el renglón 1' in resp.get_data(as_text=True)
    assert RecepcionFolio.query.count() == 0


def test_mismo_rango_en_otro_anio_no_se_cruza(admin_client, tipo):
    admin_client.post('/recepcion/create', data=datos_recepcion(
        HOY, (tipo.id, 2026, 100, 120), (tipo.id, 2025, 100, 120)))
    assert RecepcionFolio.query.count() == 2


def test_solape_con_la_db_marca_el_renglon_y_conserva_todos(admin_client, tipo, admin):
    _existente(tipo, admin)
    resp = admin_client.post('/recepcion/create', data=datos_recepcion(
        HOY, (tipo.id, 2026, 1, 5), (tipo.id, 2026, 150, 160)))
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert 'value="150"' in html and 'value="1"' in html
    assert 'se solapa con la recepción existente 100-199' in html
    assert RecepcionFolio.query.count() == 1


def test_mas_de_50_renglones_rechazado(admin_client, tipo):
    rangos = [(tipo.id, 2026, i * 10 + 1, i * 10 + 5) for i in range(51)]
    resp = admin_client.post('/recepcion/create', data=datos_recepcion(HOY, *rangos))
    assert resp.status_code == 200
    assert RecepcionFolio.query.count() == 0


def test_api_solape(admin_client, tipo, admin):
    _existente(tipo, admin)
    url = f'/recepcion/api/solape?tipo={tipo.id}&anio=2026'
    assert admin_client.get(f'{url}&desde=150&hasta=160').get_json() == {
        'solape': {'inicial': 100, 'final': 199}}
    assert admin_client.get(f'{url}&desde=300&hasta=310').get_json() == {'solape': None}
    assert admin_client.get(f'{url}&desde=x&hasta=').get_json() == {'solape': None}


def test_api_solape_exige_permiso(auth_client, tipo):
    assert auth_client.get(f'/recepcion/api/solape?tipo={tipo.id}&anio=2026&desde=1&hasta=2') \
        .status_code in (302, 403)


def test_anio_se_digita_y_acepta_el_proximo_anio(admin_client, tipo):
    """El año es un input numérico (no un select de años con folios):
    se pueden recibir folios del próximo año, que aún no tiene datos."""
    html = admin_client.get('/recepcion/create').get_data(as_text=True)
    assert 'type="number" min="2000" max="2100"' in html
    assert 'name="items-0-anioCert"' in html

    proximo = date.today().year + 1
    admin_client.post('/recepcion/create', data=datos_recepcion(
        HOY, (tipo.id, proximo, 1, 5)))
    assert {f.anioCert for f in Folio.query.all()} == {proximo}
