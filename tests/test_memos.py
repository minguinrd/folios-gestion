"""Memorándums de entrega (2027): reservar desde el Excel de Bioestadística,
entregar solo reservados al centro de su memo, anular, y la hoja de Google."""
from datetime import date
from io import BytesIO

import pytest
from openpyxl import Workbook

from app.extensions import db
from app.models.centro import Centro
from app.models.devolucion_vacia import DevolucionVacia
from app.models.entrega import Entrega
from app.models.entrega_folio import EntregaFolio
from app.models.folio import Folio
from app.models.memo import Memo
from app.services import memos as svc
from app.services import movimientos as mov
from app.services.gsheets import ENCABEZADOS, fila_folio
from app.services.memos import HEADERS_RESERVADOS
from tests.conftest import make_folio

FECHA = '15/12/2026'


def _sin_audit(*args, **kwargs):
    """Fuera de una petición no hay IP que registrar."""


def _xlsx(filas):
    wb = Workbook()
    ws = wb.active
    ws.append(HEADERS_RESERVADOS)
    for f in filas:
        ws.append(f)
    bio = BytesIO()
    wb.save(bio)
    bio.seek(0)
    return bio


def _fila(memo, folio, centro, anio=2027, tipo='DEFUNCIONES', estado='reservado'):
    return [memo, folio, tipo, anio, FECHA, centro.name, estado, 'bioest']


def _importar(client, filas):
    """Vista previa + confirmación; devuelve el HTML de la vista previa."""
    resp = client.post('/entregas/memos/importar', data={
        'archivo': (_xlsx(filas), 'reservados.xlsx')}, content_type='multipart/form-data')
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    import html as h
    import re
    m = re.search(r'name="payload" value="([^"]*)"', html)
    if m:
        client.post('/entregas/memos/importar/confirmar',
                    data={'payload': h.unescape(m.group(1))})
    return html


@pytest.fixture()
def otro_centro(app):
    c = Centro(name='Clínica Norte', direccion='Calle 2', activo=True)
    db.session.add(c)
    db.session.commit()
    return c


def _reservar(tipo, centro, numero='DPSS1-2027-0001', numeros=(5001, 5002), user=None):
    memo = Memo(numero=numero, anio=2027, secuencia=int(numero[-4:]), fecha=date(2026, 12, 15),
                centroId=centro.id, userId=user.id)
    db.session.add(memo)
    db.session.flush()
    folios = [make_folio(tipo, anio=2027, numero=n, estado='reservado') for n in numeros]
    for f in folios:
        f.memoId = memo.id
    db.session.commit()
    return memo, folios


def _entregar(folios, centro, user):
    creados, _ = mov.crear_movimiento(
        modelo=EntregaFolio, folio_ids=[f.id for f in folios], fecha=date(2026, 12, 18),
        centro_id=centro.id, user=user, log_audit=_sin_audit,
        extra={'recibidoPor': 'Ana'}, **mov.REGISTRO[EntregaFolio])
    db.session.commit()
    return creados


# ------------------------------------------------------------------ importación

def test_importar_reserva_los_validos_e_informa_rechazados(admin_client, tipo, centro, otro_centro):
    make_folio(tipo, anio=2027, numero=5001)
    make_folio(tipo, anio=2027, numero=5002)
    make_folio(tipo, anio=2027, numero=5003, estado='entregado')
    make_folio(tipo, anio=2027, numero=5004, nulo=True)
    db.session.commit()

    html = _importar(admin_client, [
        _fila('DPSS1-2027-0001', 5001, centro),
        _fila('DPSS1-2027-0001', 5002, centro),
        _fila('DPSS1-2027-0001', 5001, centro),             # repetido
        _fila('DPSS1-2027-0001', 5003, centro),             # no disponible
        _fila('DPSS1-2027-0001', 5004, centro),             # nulo
        _fila('DPSS1-2027-0001', 5005, centro),             # no existe
        _fila('DPSS1-2027-0002', 5001, otro_centro, estado='entregado'),  # estado
        _fila('DPSS-2027-1', 5002, centro),                  # número inválido
        _fila('DPSS1-2027-0001', 5002, otro_centro),        # memo con dos centros
    ])
    for motivo in ('Folio repetido en el archivo', 'El folio no está disponible',
                   'marcado como nulo', 'El folio no existe', 'solo trae reservados',
                   'Número de memo inválido', 'un memo es para un solo centro'):
        assert motivo in html, motivo

    memo = Memo.query.filter_by(numero='DPSS1-2027-0001').one()
    assert memo.centroId == centro.id and memo.elaboradoPor == 'bioest'
    reservados = Folio.query.filter_by(estado='reservado').all()
    assert sorted(f.folio for f in reservados) == [5001, 5002]
    assert {f.memoId for f in reservados} == {memo.id}


def test_importar_rechaza_otro_memo_y_memo_anulado(admin_client, admin, tipo, centro):
    _reservar(tipo, centro, numeros=(5001,), user=admin)
    anulado = Memo(numero='DPSS1-2027-0009', anio=2027, secuencia=9, fecha=date(2026, 12, 1),
                   centroId=centro.id, userId=admin.id, anulado=True)
    db.session.add(anulado)
    make_folio(tipo, anio=2027, numero=5002)
    db.session.commit()

    html = _importar(admin_client, [
        _fila('DPSS1-2027-0002', 5001, centro),
        _fila('DPSS1-2027-0009', 5002, centro),
    ])
    assert 'Ya está reservado en otro memo (DPSS1-2027-0001)' in html
    assert 'está anulado: su número no se reutiliza' in html
    assert db.session.get(Folio, Folio.query.filter_by(folio=5002).one().id).estado == 'disponible'


def test_confirmar_revalida_si_el_folio_cambio(app, admin, tipo, centro):
    f = make_folio(tipo, anio=2027, numero=5001)
    db.session.commit()
    preview, payload = svc.resolver_reservados([dict(zip(HEADERS_RESERVADOS, _fila(
        'DPSS1-2027-0001', 5001, centro)))])
    assert payload and preview[0]['error'] is None
    f.estado = 'perdido'
    db.session.commit()
    import json
    memos, reservados, omitidos = svc.reservar(
        svc.parsear_payload(json.dumps(payload)), actor=admin, log_audit=_sin_audit)
    assert (memos, reservados, omitidos) == (0, 0, 1)
    assert Memo.query.count() == 0


# --------------------------------------------------------------------- entrega

def test_reservado_se_entrega_solo_al_centro_del_memo(app, admin, tipo, centro, otro_centro):
    memo, folios = _reservar(tipo, centro, user=admin)
    assert _entregar(folios, otro_centro, admin) == 0
    assert {f.estado for f in folios} == {'reservado'}

    assert _entregar(folios, centro, admin) == 2
    assert {(f.estado, f.memoId) for f in folios} == {('entregado', memo.id)}


def test_disponible_2027_no_se_entrega_y_2026_sigue_igual(app, admin, tipo, centro):
    f27 = make_folio(tipo, anio=2027, numero=7001)
    f26 = make_folio(tipo, anio=2026, numero=7002)
    db.session.commit()
    assert 'reservado en un memorándum' in svc.motivo_no_entregable(f27, centro.id)
    assert _entregar([f27, f26], centro, admin) == 1
    assert (f27.estado, f26.estado) == ('disponible', 'entregado')


def test_api_disponibles_suma_reservados_del_centro(admin_client, admin, tipo, centro, otro_centro):
    _reservar(tipo, centro, user=admin)
    make_folio(tipo, anio=2027, numero=5003)  # disponible sin memo: no entregable
    db.session.commit()
    url = f'/entregas/api/folios-disponibles?tipo={tipo.id}&anio=2027'
    assert admin_client.get(url).get_json() == []
    folios = admin_client.get(f'{url}&centro={centro.id}').get_json()
    assert [f['folio'] for f in folios] == [5001, 5002]
    assert admin_client.get(f'{url}&centro={otro_centro.id}').get_json() == []


def test_importar_entregas_rechaza_disponible_2027(admin_client, tipo, centro, admin):
    from tests.test_importar_entregas import post_importar
    make_folio(tipo, anio=2027, numero=7001)
    db.session.commit()
    resp = post_importar(admin_client, [[7001, tipo.name, 2027, '18/12/2026', centro.name,
                                         admin.username]])
    assert 'debe estar reservado en un memorándum' in resp.get_data(as_text=True)


def test_editar_entrega_no_cambia_el_centro_del_memo(app, admin, tipo, centro, otro_centro):
    _, folios = _reservar(tipo, centro, user=admin)
    _entregar(folios, centro, admin)
    entrega = Entrega.query.one()
    with pytest.raises(mov.ErrorEdicion, match='memorándum'):
        mov.editar_encabezado(EntregaFolio, entrega, fecha=entrega.fecha, centro_id=otro_centro.id,
                              recibido_por='Ana', actor=admin, log_audit=_sin_audit)


def test_anular_entrega_vuelve_a_reservado(app, admin, tipo, centro):
    memo, folios = _reservar(tipo, centro, user=admin)
    _entregar(folios, centro, admin)
    mov.anular(EntregaFolio, Entrega.query.one(), actor=admin, log_audit=_sin_audit)
    db.session.commit()
    assert {(f.estado, f.memoId) for f in folios} == {('reservado', memo.id)}


def test_devuelto_en_blanco_conserva_memo_y_pide_uno_nuevo(app, admin, tipo, centro):
    memo, folios = _reservar(tipo, centro, numeros=(5001,), user=admin)
    _entregar(folios, centro, admin)
    mov.liberar_en_blanco(folio_ids=[folios[0].id], fecha=date(2026, 12, 19), actor=admin,
                          log_audit=_sin_audit)
    db.session.commit()
    f = folios[0]
    assert (f.estado, f.memoId) == ('devuelto_vacio', memo.id)
    assert DevolucionVacia.query.one().memoId == memo.id
    assert svc.motivo_no_entregable(f, centro.id)          # sin memo nuevo no sale
    assert svc.motivo_no_reservable(f, 'DPSS1-2027-0002') is None  # otro memo sí lo toma
    assert fila_folio(f)[ENCABEZADOS.index('Memo')] == 'DPSS1-2027-0001 (devuelto en blanco)'


# --------------------------------------------------------------------- anular

def test_anular_memo_libera_reservados(admin_client, admin, tipo, centro):
    memo, folios = _reservar(tipo, centro, user=admin)
    resp = admin_client.post(f'/entregas/memos/{memo.id}/anular', follow_redirects=True)
    assert '2 folios vuelven a estar disponibles' in resp.get_data(as_text=True)
    assert {(f.estado, f.memoId) for f in folios} == {('disponible', None)}
    assert db.session.get(Memo, memo.id).anulado


def test_anular_memo_con_folio_entregado_no_toca_nada(app, admin, tipo, centro):
    memo, folios = _reservar(tipo, centro, user=admin)
    _entregar(folios[:1], centro, admin)
    with pytest.raises(svc.ErrorMemo, match='Anule antes la entrega'):
        svc.anular(memo, actor=admin, log_audit=_sin_audit)
    assert folios[1].estado == 'reservado' and not memo.anulado


def test_anular_requiere_permiso(auth_client, admin, tipo, centro):
    memo, _ = _reservar(tipo, centro, user=admin)
    resp = auth_client.post(f'/entregas/memos/{memo.id}/anular')
    assert resp.status_code in (302, 403)
    assert not db.session.get(Memo, memo.id).anulado


# ------------------------------------------------------------- hoja y páginas

def test_hoja_lleva_memo_al_final_y_centro_del_reservado(app, admin, tipo, centro):
    assert ENCABEZADOS[-1] == 'Memo' and ENCABEZADOS[:13][-1] == 'Recibido Por'
    _, folios = _reservar(tipo, centro, numeros=(5001,), user=admin)
    fila = fila_folio(folios[0])
    assert fila[ENCABEZADOS.index('Estado')] == 'reservado'
    assert fila[ENCABEZADOS.index('Centro')] == centro.name
    assert fila[ENCABEZADOS.index('Memo')] == 'DPSS1-2027-0001'
    assert fila[ENCABEZADOS.index('Fecha Entrega')] == '-'


def test_listado_detalle_y_pdf(admin_client, admin, tipo, centro, monkeypatch):
    memo, _ = _reservar(tipo, centro, user=admin)
    assert 'DPSS1-2027-0001' in admin_client.get('/entregas/memos').get_data(as_text=True)
    detalle = admin_client.get(f'/entregas/memos/{memo.id}').get_data(as_text=True)
    assert 'Reservado' in detalle and centro.name in detalle
    try:
        import weasyprint
    except OSError as exc:
        pytest.skip(f'weasyprint sin libpango (solo Docker): {exc}')
    capturado = []

    class _FakeHTML:
        def __init__(self, string=None, **kwargs):
            capturado.append(string)

        def write_pdf(self):
            return b'%PDF-1.4 fake'

    monkeypatch.setattr(weasyprint, 'HTML', _FakeHTML)
    resp = admin_client.get(f'/entregas/memos/{memo.id}/pdf')
    assert resp.status_code == 200 and resp.mimetype == 'application/pdf'
    html = capturado[0]
    assert 'N.º: DPSS1-2027-0001' in html and centro.name in html
    assert '<td class="num">5001</td><td class="num">5002</td><td class="num">2</td>' in html


def test_correccion_manual_no_libera_un_reservado(admin_client, admin, tipo, centro):
    _, folios = _reservar(tipo, centro, numeros=(5001,), user=admin)
    admin_client.post(f'/folios/{folios[0].id}/estado', data={'estado': 'disponible'})
    assert db.session.get(Folio, folios[0].id).estado == 'reservado'
