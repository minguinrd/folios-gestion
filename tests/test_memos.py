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
from app.services.reglas_memo import motivo_no_entregable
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


def _fila(memo, folio, centro, anio=2027, tipo='DEFUNCIONES', estado='reservado', hasta=None):
    """Una fila = un rango; sin `hasta`, el rango de un solo folio."""
    return [memo, tipo, anio, folio, folio if hasta is None else hasta, FECHA, centro.name,
            estado, 'bioest']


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


def _entregar(folios, centro, user, memo=None):
    creados, _ = mov.crear_movimiento(
        modelo=EntregaFolio, folio_ids=[f.id for f in folios], fecha=date(2026, 12, 18),
        centro_id=centro.id, user=user, log_audit=_sin_audit,
        extra={'recibidoPor': 'Ana'}, memo=memo, **mov.REGISTRO[EntregaFolio])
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
        _fila('DPSS1-2026-0001', 5001, centro),
        _fila('DPSS1-2026-0001', 5002, centro),
        _fila('DPSS1-2026-0003', 5001, centro),             # repetido
        _fila('DPSS1-2026-0004', 5003, centro),             # no disponible
        _fila('DPSS1-2026-0005', 5004, centro),             # nulo
        _fila('DPSS1-2026-0006', 5005, centro),             # no existe
        _fila('DPSS1-2026-0002', 5001, otro_centro, estado='entregado'),  # estado
        _fila('DPSS-2027-1', 5002, centro),                  # número inválido
        _fila('DPSS1-2026-0007', 5002, centro),
        _fila('DPSS1-2026-0007', 5002, otro_centro),        # memo con dos centros
    ])
    for motivo in ('Folios repetidos en el archivo (fila 1): 5001', 'El folio no está disponible',
                   'marcado como nulo', 'No existen los folios: 5005', 'solo trae reservados',
                   'Número de memo inválido', 'un memo es para un solo centro'):
        assert motivo in html, motivo

    memo = Memo.query.filter_by(numero='DPSS1-2026-0001').one()
    assert memo.centroId == centro.id and memo.elaboradoPor == 'bioest'
    reservados = Folio.query.filter_by(estado='reservado').all()
    assert sorted(f.folio for f in reservados) == [5001, 5002]
    assert {f.memoId for f in reservados} == {memo.id}


def test_importar_por_rangos_es_todo_o_nada_por_fila(admin_client, tipo, centro):
    for n in range(6001, 6011):
        make_folio(tipo, anio=2027, numero=n)
    make_folio(tipo, anio=2027, numero=6013, estado='entregado')
    for n in (6020, 6021):
        make_folio(tipo, anio=2027, numero=n, estado='devuelto_vacio')
    make_folio(tipo, anio=2027, numero=6022)
    db.session.commit()

    html = _importar(admin_client, [
        _fila('DPSS1-2026-0001', 6001, centro, hasta=6008),   # válida: 8 folios
        _fila('DPSS1-2026-0002', 6009, centro, hasta=6013),   # 6011–6012 no existen, 6013 entregado
        _fila('DPSS1-2026-0003', 6008, centro, hasta=6010),   # 6008 ya en la fila 1
        _fila('DPSS1-2026-0004', 6020, centro, hasta=6022),   # mezcla vacíos con disponible
        _fila('DPSS1-2026-0001', 6020, centro, hasta=6021),   # solo vacíos: válida
        _fila('DPSS1-2026-0005', 6010, centro, hasta=6009),   # al revés
    ])
    assert 'No existen los folios: 6011, 6012' in html
    assert 'Folios repetidos en el archivo (fila 1): 6008' in html
    assert 'mezcla devueltos en blanco (6020, 6021) con disponibles' in html
    assert 'El folio final debe ser mayor o igual al inicial' in html
    reservados = sorted(f.folio for f in Folio.query.filter_by(estado='reservado'))
    assert reservados == [*range(6001, 6009), 6020, 6021]   # la fila 2 no reservó 6009–6010


def test_importar_un_memo_es_todo_o_nada_y_de_una_sola_fecha(admin_client, admin, tipo, centro):
    for n in (7001, 7002, 7003, 7010, 7011, 7020):
        make_folio(tipo, anio=2027, numero=n)
    make_folio(tipo, anio=2027, numero=7004, estado='entregado')
    _reservar(tipo, centro, numero='DPSS1-2027-0009', numeros=(7030,), user=admin)  # fecha 15/12/2026
    db.session.commit()
    otra_fecha = _fila('DPSS1-2027-0006', 7011, centro)
    otra_fecha[5] = '20/12/2026'
    tarde = _fila('DPSS1-2027-0009', 7020, centro)
    tarde[5] = '16/12/2026'
    html = _importar(admin_client, [
        _fila('DPSS1-2027-0005', 7001, centro, hasta=7002),   # mismo memo: válidas
        _fila('DPSS1-2027-0005', 7003, centro),
        _fila('DPSS1-2027-0006', 7010, centro),               # válida, pero su memo falla
        _fila('DPSS1-2027-0006', 7004, centro),               # entregado
        otra_fecha,                                           # otra fecha en el mismo memo
        tarde,                                                # memo existente con otra fecha
    ])
    assert 'El memo DPSS1-2027-0006 tiene filas con error: no se importa ninguna de sus filas' in html
    assert 'trae otra fecha (15/12/2026) en una fila anterior' in html
    assert 'El memo DPSS1-2027-0009 ya existe con fecha 15/12/2026' in html
    memo = Memo.query.filter_by(numero='DPSS1-2027-0005').one()
    assert sorted(f.folio for f in Folio.query.filter_by(memoId=memo.id)) == [7001, 7002, 7003]
    assert Memo.query.filter_by(numero='DPSS1-2027-0006').count() == 0
    assert Folio.query.filter_by(folio=7010).one().estado == 'disponible'
    assert Folio.query.filter_by(folio=7020).one().estado == 'disponible'


def test_importar_rechaza_otro_memo_y_memo_anulado(admin_client, admin, tipo, centro):
    _reservar(tipo, centro, numeros=(5001,), user=admin)
    anulado = Memo(numero='DPSS1-2026-0009', anio=2026, secuencia=9, fecha=date(2026, 12, 1),
                   centroId=centro.id, userId=admin.id, anulado=True)
    db.session.add(anulado)
    make_folio(tipo, anio=2027, numero=5002)
    db.session.commit()

    html = _importar(admin_client, [
        _fila('DPSS1-2026-0002', 5001, centro),
        _fila('DPSS1-2026-0009', 5002, centro),
    ])
    assert 'Ya está reservado en otro memo (DPSS1-2027-0001)' in html
    assert 'está anulado: su número no se reutiliza' in html
    assert db.session.get(Folio, Folio.query.filter_by(folio=5002).one().id).estado == 'disponible'


def test_confirmar_revalida_si_el_folio_cambio(app, admin, tipo, centro):
    f = make_folio(tipo, anio=2027, numero=5001)
    db.session.commit()
    preview, payload = svc.resolver_reservados([dict(zip(HEADERS_RESERVADOS, _fila(
        'DPSS1-2026-0001', 5001, centro)))])
    assert payload and preview[0]['error'] is None
    f.estado = 'perdido'
    db.session.commit()
    import json
    memos, reservados, omitidos = svc.reservar(
        svc.parsear_payload(json.dumps(payload)), actor=admin, log_audit=_sin_audit)
    assert (memos, reservados, omitidos) == (0, 0, 1)
    assert Memo.query.count() == 0


# --------------------------------------------------------------------- entrega

def test_reservado_solo_se_entrega_desde_su_memo(app, admin, tipo, centro, otro_centro):
    memo, folios = _reservar(tipo, centro, user=admin)
    assert _entregar(folios, centro, admin) == 0                # Nueva entrega: sin memo
    assert 'se entrega desde ese memo' in motivo_no_entregable(folios[0], centro.id)
    assert _entregar(folios, otro_centro, admin, memo) == 0
    assert {f.estado for f in folios} == {'reservado'}

    assert _entregar(folios, centro, admin, memo) == 2
    assert {(f.estado, f.memoId) for f in folios} == {('entregado', memo.id)}
    assert Entrega.query.one().memoId == memo.id


def test_disponible_2027_no_se_entrega_y_2026_sigue_igual(app, admin, tipo, centro):
    f27 = make_folio(tipo, anio=2027, numero=7001)
    f26 = make_folio(tipo, anio=2026, numero=7002)
    db.session.commit()
    assert 'reservado en un memorándum' in motivo_no_entregable(f27, centro.id)
    assert _entregar([f27, f26], centro, admin) == 1
    assert (f27.estado, f26.estado) == ('disponible', 'entregado')


def test_nueva_entrega_no_ofrece_reservados_ni_2027(admin_client, admin, tipo, centro):
    _reservar(tipo, centro, user=admin)
    make_folio(tipo, anio=2027, numero=5003)  # disponible sin memo: no entregable
    db.session.commit()
    url = f'/entregas/api/folios-disponibles?tipo={tipo.id}&anio=2027'
    assert admin_client.get(url).get_json() == []
    assert admin_client.get(f'{url}&centro={centro.id}').get_json() == []


def test_ya_no_hay_importacion_de_entregas(admin_client):
    assert admin_client.get('/entregas/importar').status_code == 404
    assert admin_client.get('/entregas/plantilla').status_code == 404
    assert 'Importar' not in admin_client.get('/entregas/').get_data(as_text=True).split('Memorándums')[0][-400:]


def test_editar_entrega_no_cambia_el_centro_del_memo(app, admin, tipo, centro, otro_centro):
    memo, folios = _reservar(tipo, centro, user=admin)
    _entregar(folios, centro, admin, memo)
    entrega = Entrega.query.one()
    with pytest.raises(mov.ErrorEdicion, match='memorándum'):
        mov.editar_encabezado(EntregaFolio, entrega, fecha=entrega.fecha, centro_id=otro_centro.id,
                              recibido_por='Ana', actor=admin, log_audit=_sin_audit)


def test_anular_entrega_vuelve_a_reservado(app, admin, tipo, centro):
    memo, folios = _reservar(tipo, centro, user=admin)
    _entregar(folios, centro, admin, memo)
    mov.anular(EntregaFolio, Entrega.query.one(), actor=admin, log_audit=_sin_audit)
    db.session.commit()
    assert {(f.estado, f.memoId) for f in folios} == {('reservado', memo.id)}


def test_devuelto_en_blanco_conserva_memo_y_pide_uno_nuevo(app, admin, tipo, centro):
    memo, folios = _reservar(tipo, centro, numeros=(5001,), user=admin)
    _entregar(folios, centro, admin, memo)
    mov.liberar_en_blanco(folio_ids=[folios[0].id], fecha=date(2026, 12, 19), actor=admin,
                          log_audit=_sin_audit)
    db.session.commit()
    f = folios[0]
    assert (f.estado, f.memoId) == ('devuelto_vacio', memo.id)
    assert DevolucionVacia.query.one().memoId == memo.id
    assert motivo_no_entregable(f, centro.id)          # sin memo nuevo no sale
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
    _entregar(folios[:1], centro, admin, memo)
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


def test_memo_pasa_a_entregado_y_vuelve_al_anular_la_entrega(admin_client, admin, tipo, centro):
    memo, folios = _reservar(tipo, centro, user=admin)
    _reservar(tipo, centro, numero='DPSS1-2027-0002', numeros=(5003,), user=admin)
    _entregar(folios, centro, admin, memo)

    def listado(estado):
        html = admin_client.get(f'/entregas/memos?estado={estado}').get_data(as_text=True)
        return ['DPSS1-2027-0001<' in html, 'DPSS1-2027-0002<' in html,
                '>Entregado</span>' in html, '>Vigente</span>' in html]

    insignia = '<span class="badge bg-info text-dark ms-2">Entregado</span>'
    assert listado('') == [True, True, True, True]
    assert listado('entregado') == [True, False, True, False]
    assert listado('vigente') == [False, True, False, True]
    assert insignia in admin_client.get(f'/entregas/memos/{memo.id}').get_data(as_text=True)

    mov.anular(EntregaFolio, Entrega.query.one(), actor=admin, log_audit=_sin_audit)
    db.session.commit()
    assert listado('entregado')[:2] == [False, False]
    assert listado('vigente')[:2] == [True, True]
    assert insignia not in admin_client.get(f'/entregas/memos/{memo.id}').get_data(as_text=True)


def test_correccion_manual_no_libera_un_reservado(admin_client, admin, tipo, centro):
    _, folios = _reservar(tipo, centro, numeros=(5001,), user=admin)
    admin_client.post(f'/folios/{folios[0].id}/estado', data={'estado': 'disponible'})
    assert db.session.get(Folio, folios[0].id).estado == 'reservado'


# ------------------------------------------------------------ crear en la app

def _form_nuevo(client, centro, folios, fecha='19/12/2026'):
    return client.post('/entregas/memos/nuevo', data={
        'centroId': centro.id, 'fecha': fecha,
        'folio_ids': [f.id for f in folios]}, follow_redirects=True)


def test_crear_numera_tras_el_ultimo_del_anio(app, admin, tipo, centro):
    anio = svc.anio_numeracion()
    db.session.add(Memo(numero=f'DPSS1-{anio}-0041', anio=anio, secuencia=41, fecha=date.today(),
                        centroId=centro.id, userId=admin.id, anulado=True))
    db.session.add(Memo(numero=f'DPSS1-{anio - 1}-0099', anio=anio - 1, secuencia=99,
                        fecha=date(anio - 1, 6, 1), centroId=centro.id, userId=admin.id))
    folios = [make_folio(tipo, anio=2027, numero=n) for n in (8001, 8002)]
    db.session.commit()
    memo = svc.crear(centro_id=centro.id, fecha=date.today(), folio_ids=[f.id for f in folios],
                     actor=admin, log_audit=_sin_audit)
    db.session.commit()
    assert memo.numero == f'DPSS1-{anio}-0042'   # el anulado cuenta: no se reutiliza
    assert {(f.estado, f.memoId) for f in folios} == {('reservado', memo.id)}
    assert memo.elaboradoPor == admin.username


def test_crear_usa_el_prefijo_de_la_marca(app, admin, tipo, centro):
    from app.models.marca import get_marca
    get_marca().memo_prefijo = 'DPSSI'
    f = make_folio(tipo, anio=2027, numero=8001)
    db.session.commit()
    memo = svc.crear(centro_id=centro.id, fecha=date.today(), folio_ids=[f.id],
                     actor=admin, log_audit=_sin_audit)
    assert memo.numero == f'DPSSI-{svc.anio_numeracion()}-0001'


def test_numeracion_empieza_en_2027(app, admin, tipo, centro, monkeypatch):
    class Hoy(date):
        @classmethod
        def today(cls):
            return date(2026, 12, 21)
    monkeypatch.setattr(svc, 'date', Hoy)
    f = make_folio(tipo, anio=2027, numero=8001)
    db.session.commit()
    memo = svc.crear(centro_id=centro.id, fecha=date(2026, 12, 21), folio_ids=[f.id],
                     actor=admin, log_audit=_sin_audit)
    assert (memo.numero, memo.anio) == ('DPSS1-2027-0001', 2027)


def test_crear_es_todo_o_nada(app, admin, tipo, centro):
    libre = make_folio(tipo, anio=2027, numero=8001)
    ocupado = make_folio(tipo, anio=2027, numero=8002, estado='entregado')
    db.session.commit()
    with pytest.raises(svc.ErrorMemo, match='8002'):
        svc.crear(centro_id=centro.id, fecha=date.today(), folio_ids=[libre.id, ocupado.id],
                  actor=admin, log_audit=_sin_audit)
    db.session.rollback()
    assert Memo.query.count() == 0 and libre.estado == 'disponible'


def test_operador_crea_memo_desde_la_pagina(auth_client, tipo, centro):
    folios = [make_folio(tipo, anio=2027, numero=n) for n in (8001, 8002, 8003)]
    db.session.commit()
    pagina = auth_client.get('/entregas/memos/nuevo').get_data(as_text=True)
    assert f'DPSS1-{svc.anio_numeracion()}-0001' in pagina      # número que tomará
    reservables = auth_client.get(
        f'/entregas/memos/api/reservables?tipo={tipo.id}&anio=2027').get_json()
    assert [r['folio'] for r in reservables] == [8001, 8002, 8003]

    html = _form_nuevo(auth_client, centro, folios[:2]).get_data(as_text=True)
    assert f'Memorándum DPSS1-{svc.anio_numeracion()}-0001 creado: 2 folios reservados' in html
    memo = Memo.query.one()
    assert memo.fecha == date(2026, 12, 19) and memo.centroId == centro.id
    assert [f.estado for f in folios] == ['reservado', 'reservado', 'disponible']


def test_lectura_no_crea_memos(client, tipo, centro):
    from tests.conftest import make_user
    make_user('lector', 'lectura')
    client.post('/auth/login', data={'username': 'lector', 'password': 'pass12345'})
    f = make_folio(tipo, anio=2027, numero=8001)
    db.session.commit()
    _form_nuevo(client, centro, [f])
    assert Memo.query.count() == 0


def test_importar_exige_el_prefijo_vigente(admin_client, tipo, centro):
    make_folio(tipo, anio=2027, numero=5001)
    db.session.commit()
    html = _importar(admin_client, [_fila('OTRA-2027-0001', 5001, centro)])
    assert 'use DPSS1-AAAA-NNNN' in html and Memo.query.count() == 0


def test_marca_guarda_el_prefijo_en_mayusculas(admin_client):
    from app.models.marca import get_marca
    admin_client.post('/marca/', data={'nombre': 'Gestión de Folios', 'memo_prefijo': ' dpss1 '})
    assert get_marca().memo_prefijo == 'DPSS1'
    admin_client.post('/marca/', data={'nombre': 'Gestión de Folios', 'memo_prefijo': 'DP-1'})
    assert get_marca().memo_prefijo == 'DPSS1'   # inválido: no se guarda


# ------------------------------------------------- entregar memo y sugeridos

def test_entregar_memo_completo_desde_su_detalle(auth_client, admin, tipo, centro):
    memo, folios = _reservar(tipo, centro, user=admin)
    detalle = auth_client.get(f'/entregas/memos/{memo.id}').get_data(as_text=True)
    assert 'Entregar este memo' in detalle
    html = auth_client.post(f'/entregas/memos/{memo.id}/entregar', data={
        'fechaEntrega': '19/12/2026', 'recibidoPor': 'Ana Pérez'},
        follow_redirects=True).get_data(as_text=True)
    assert '1 entrega registrada con 2 folios' in html
    entrega = Entrega.query.one()
    assert (entrega.centroId, entrega.recibidoPor) == (centro.id, 'Ana Pérez')
    assert {(f.estado, f.memoId) for f in folios} == {('entregado', memo.id)}
    assert 'Entregar este memo' not in auth_client.get(
        f'/entregas/memos/{memo.id}').get_data(as_text=True)   # ya no quedan reservados


def test_entregar_memo_anulado_no_entrega(auth_client, admin, tipo, centro):
    memo, folios = _reservar(tipo, centro, user=admin)
    memo.anulado = True
    db.session.commit()
    auth_client.post(f'/entregas/memos/{memo.id}/entregar', data={
        'fechaEntrega': '19/12/2026', 'recibidoPor': 'Ana'})
    assert Entrega.query.count() == 0 and folios[0].estado == 'reservado'


def test_sugerido_descuenta_los_reservados_del_centro(app, admin, tipo, centro, otro_centro):
    from app.models.centro_objetivo import CentroObjetivo
    from app.services.sugeridos import sugerencias_centro
    db.session.add(CentroObjetivo(centroId=centro.id, tipoCert_id=tipo.id, cantidad=10,
                                  userId=admin.id))
    _reservar(tipo, centro, numeros=(5001, 5002, 5003), user=admin)
    _reservar(tipo, otro_centro, numero='DPSS1-2027-0002', numeros=(5004,), user=admin)
    r = next(s for s in sugerencias_centro(centro.id) if s['tipo']['id'] == tipo.id)
    assert (r['objetivo'], r['reservados'], r['sugerido']) == (10, 3, 7)


def test_importar_admite_fecha_de_diciembre_del_anio_anterior(admin_client, tipo, centro):
    make_folio(tipo, anio=2027, numero=5001)
    make_folio(tipo, anio=2027, numero=5002)
    db.session.commit()
    html = _importar(admin_client, [_fila('DPSS1-2027-0001', 5001, centro),   # fecha 15/12/2026
                                    _fila('DPSS1-2028-0001', 5002, centro)])
    assert ('El año del memo DPSS1-2028-0001 no coincide con su fecha (15/12/2026): '
            'la fecha debe ser de 2028 o de diciembre de 2027.') in html
    assert [m.numero for m in Memo.query.all()] == ['DPSS1-2027-0001']


def test_fecha_admitida():
    assert svc.fecha_admitida(2027, date(2027, 1, 1)) and svc.fecha_admitida(2027, date(2027, 12, 31))
    assert svc.fecha_admitida(2027, date(2026, 12, 1))
    assert not svc.fecha_admitida(2027, date(2026, 11, 30))
    assert not svc.fecha_admitida(2027, date(2028, 1, 1))


def test_crear_numera_con_el_anio_de_los_folios(app, admin, tipo, centro):
    f28 = make_folio(tipo, anio=2028, numero=8001)
    f27 = make_folio(tipo, anio=2027, numero=8002)
    db.session.commit()
    with pytest.raises(svc.ErrorMemo, match='folios de un solo año: vienen de 2027, 2028'):
        svc.crear(centro_id=centro.id, fecha=date(2027, 12, 10), folio_ids=[f28.id, f27.id],
                  actor=admin, log_audit=_sin_audit)
    with pytest.raises(svc.ErrorMemo, match='debe ser de 2028 o de diciembre de 2027'):
        svc.crear(centro_id=centro.id, fecha=date(2027, 11, 30), folio_ids=[f28.id],
                  actor=admin, log_audit=_sin_audit)
    memo = svc.crear(centro_id=centro.id, fecha=date(2027, 12, 10), folio_ids=[f28.id],
                     actor=admin, log_audit=_sin_audit)
    assert (memo.numero, memo.anio) == ('DPSS1-2028-0001', 2028)


def test_editar_memo_valida_la_fecha(app, admin, tipo, centro):
    memo, folios = _reservar(tipo, centro, numeros=(5001,), user=admin)
    ids = [f.id for f in folios]
    with pytest.raises(svc.ErrorMemo, match='debe ser de 2027 o de diciembre de 2026'):
        svc.editar(memo, folio_ids=ids, fecha=date(2026, 11, 1), actor=admin, log_audit=_sin_audit)


# ---------------------------------------------------- reportes y dashboard

def test_reportes_muestran_memo_y_centro_del_reservado(admin_client, admin, tipo, centro):
    from app.reportes import COLUMNAS_REPORTE, fila_reporte
    _, folios = _reservar(tipo, centro, numeros=(5001,), user=admin)
    fila = dict(zip(COLUMNAS_REPORTE, fila_reporte(folios[0])))
    assert (fila['Centro'], fila['Estado'], fila['Memo']) == (centro.name, 'reservado',
                                                              'DPSS1-2027-0001')
    datos = admin_client.get('/reportes/api/data?anioCert=2027').get_json()
    assert [(f['memo'], f['centro']) for f in datos['folios']] == [('DPSS1-2027-0001', centro.name)]


def test_dashboard_cuenta_reservados(admin_client, admin, tipo, centro):
    from app.models.folio import Folio as F
    from app.services.kpis import conteos_folios
    _reservar(tipo, centro, numeros=(5001, 5002), user=admin)
    make_folio(tipo, anio=2027, numero=5003)
    db.session.commit()
    k = conteos_folios(F.query.filter(F.anioCert == 2027))
    assert (k['reservados'], k['disponibles']) == (2, 1)
    html = admin_client.get('/dashboard/?anioCert=2027').get_data(as_text=True)
    assert 'data-kpi="reservado"' in html and 'Reservados: 2.' in html
    desglose = admin_client.get('/dashboard/api/folios_por_tipo?filter=reservado&anioCert=2027')
    assert desglose.get_json()['tipos'][0]['cantidad'] == 2


# ------------------------------------------------------------ editar el memo

def test_editar_memo_reservado_agrega_y_quita(app, admin, tipo, centro):
    memo, folios = _reservar(tipo, centro, user=admin)
    nuevo = make_folio(tipo, anio=2027, numero=5003)
    db.session.commit()
    assert svc.editar(memo, folio_ids=[folios[0].id, nuevo.id], fecha=memo.fecha,
                      actor=admin, log_audit=_sin_audit) == (1, 1)
    db.session.commit()
    assert (nuevo.estado, nuevo.memoId) == ('reservado', memo.id)
    assert (folios[1].estado, folios[1].memoId) == ('disponible', None)
    with pytest.raises(svc.ErrorMemo, match='al menos un folio'):
        svc.editar(memo, folio_ids=[], fecha=memo.fecha, actor=admin, log_audit=_sin_audit)


def test_editar_memo_entregado_ajusta_su_entrega(app, admin, tipo, centro):
    memo, folios = _reservar(tipo, centro, user=admin)
    _entregar(folios, centro, admin, memo)
    nuevo = make_folio(tipo, anio=2027, numero=5003)
    db.session.commit()
    svc.editar(memo, folio_ids=[folios[0].id, nuevo.id], fecha=memo.fecha,
               actor=admin, log_audit=_sin_audit)
    db.session.commit()
    entrega = Entrega.query.one()
    assert sorted(r.folio.folio for r in EntregaFolio.query.filter_by(entregaId=entrega.id)) == [5001, 5003]
    assert nuevo.estado == 'entregado' and nuevo.entrega.recibidoPor == 'Ana'
    assert (folios[1].estado, folios[1].memoId, folios[1].entrega) == ('disponible', None, None)


def test_entrega_con_memo_no_edita_folios_por_su_cuenta(app, admin, tipo, centro):
    memo, folios = _reservar(tipo, centro, user=admin)
    _entregar(folios, centro, admin, memo)
    entrega = Entrega.query.one()
    with pytest.raises(mov.ErrorEdicion, match='editando el memo'):
        mov.editar_folios(modelo=EntregaFolio, encabezado=entrega, folio_ids=[folios[0].id],
                          actor=admin, log_audit=_sin_audit)


def test_pagina_editar_memo(admin_client, admin, tipo, centro):
    memo, folios = _reservar(tipo, centro, user=admin)
    html = admin_client.get(f'/entregas/memos/{memo.id}/editar').get_data(as_text=True)
    assert 'Editar memorándum DPSS1-2027-0001' in html and 'value="5001"' in html
    resp = admin_client.post(f'/entregas/memos/{memo.id}/editar', data={
        'fecha': '18/12/2026', 'centroId': centro.id, 'folio_ids': [folios[0].id]},
        follow_redirects=True)
    assert '1 quitado' in resp.get_data(as_text=True)
    assert folios[1].memoId is None


# ------------------------------------------------- aplicar el memo en Nueva entrega

def _form_entrega(memo, folio_ids, centro_id):
    return {'memoId': memo.id, 'folio_ids': folio_ids, 'centroId': centro_id,
            'fechaEntrega': '18/12/2026', 'recibidoPor': 'Ana'}


def test_nueva_entrega_aplica_el_memo(admin_client, admin, tipo, centro, otro_centro):
    memo, folios = _reservar(tipo, centro, user=admin)
    html = admin_client.get('/entregas/create').get_data(as_text=True)
    assert 'DPSS1-2027-0001 · Centro de Prueba · 2 folios' in html
    # El centro y los folios los manda el memo, no el formulario.
    resp = admin_client.post('/entregas/create', follow_redirects=True,
                             data=_form_entrega(memo, [folios[0].id], otro_centro.id))
    assert '1 entrega registrada con 2 folios' in resp.get_data(as_text=True)
    entrega = Entrega.query.one()
    assert (entrega.memoId, entrega.centroId) == (memo.id, centro.id)
    assert {f.estado for f in folios} == {'entregado'}
    assert 'DPSS1-2027-0001' not in admin_client.get('/entregas/create').get_data(as_text=True)


def test_nueva_entrega_no_aplica_un_memo_ya_entregado(admin_client, admin, tipo, centro):
    memo, folios = _reservar(tipo, centro, user=admin)
    _entregar(folios, centro, admin, memo)
    resp = admin_client.post('/entregas/create', follow_redirects=True,
                             data=_form_entrega(memo, [folios[0].id], centro.id))
    assert Entrega.query.count() == 1
    assert 'El memo DPSS1-2027-0001 ya se entregó' in resp.get_data(as_text=True)


def test_reservables_marcan_los_devueltos_vacios(admin_client, tipo):
    make_folio(tipo, anio=2027, numero=8001)
    make_folio(tipo, anio=2027, numero=8002, estado='devuelto_vacio')
    db.session.commit()
    datos = admin_client.get(f'/entregas/memos/api/reservables?tipo={tipo.id}&anio=2027').get_json()
    assert [(f['folio'], f['vacio']) for f in datos] == [(8001, False), (8002, True)]
