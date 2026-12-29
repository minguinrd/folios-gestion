"""Detalle del centro: filtro por año del folio. Permiso `centros.ver` (solo lectura)."""

from datetime import date
from io import BytesIO

import pytest
from openpyxl import load_workbook

from app.extensions import db
from app.models.devolucion_folio import DevolucionFolio
from app.models.entrega_folio import EntregaFolio
from app.models.permiso_usuario import PermisoUsuario
from tests.conftest import make_folio

HOY = date.today().year
ANTES = HOY - 1


@pytest.fixture()
def dos_anios(app, tipo, centro, operador):
    """Año en curso: 8001 pendiente, 8002 devuelto. Año anterior: 9001 pendiente, 9002
    devuelto — ambos movidos este año: manda el año del folio, no el de la fecha."""
    for anio, base in ((HOY, 8000), (ANTES, 9000)):
        for n, estado in ((base + 1, 'entregado'), (base + 2, 'devuelto')):
            f = make_folio(tipo, anio=anio, numero=n, estado=estado)
            db.session.add(EntregaFolio(folio_id=f.id, fechaEntrega=date(HOY, 1, 2),
                                        centroId=centro.id, userId=operador.id))
            if estado == 'devuelto':
                db.session.add(DevolucionFolio(folio_id=f.id, fechaDevolucion=date(HOY, 1, 3),
                                               centroId=centro.id, userId=operador.id))
    db.session.commit()
    return centro


def _detalle(client, centro, qs=''):
    resp = client.get(f'/centros/{centro.id}/detail{qs}')
    assert resp.status_code == 200
    return resp.get_data(as_text=True)


@pytest.mark.parametrize('qs, visibles, cuentas', [
    ('', (8001, 8002), (1, 2, 1)),
    (f'?anioCert={ANTES}', (9001, 9002), (1, 2, 1)),
    ('?anioCert=', (8001, 8002, 9001, 9002), (2, 4, 2)),
])
def test_pestanas_filtran_por_anio_del_folio(admin_client, dos_anios, qs, visibles, cuentas):
    html = _detalle(admin_client, dos_anios, qs)
    for numero in (8001, 8002, 9001, 9002):
        assert (f'>{numero}</a>' in html) == (numero in visibles), numero
    for pestana, n in zip(('Pendientes', 'Todos entregados', 'Devueltos'), cuentas):
        assert f'{pestana} ({n})' in html


def test_avisa_de_pendientes_de_otros_anios(admin_client, dos_anios):
    assert '1 folio pendiente de otros años' in ' '.join(_detalle(admin_client, dos_anios).split())
    assert 'pendientes-otros-anios' not in _detalle(admin_client, dos_anios, '?anioCert=')


@pytest.mark.parametrize('qs, esperados', [
    ('', {8001, 8002}), (f'?anioCert={ANTES}', {9001, 9002}),
    ('?anioCert=', {8001, 8002, 9001, 9002}),
])
def test_excel_respeta_el_anio(admin_client, dos_anios, qs, esperados):
    resp = admin_client.get(f'/centros/{dos_anios.id}/export/excel{qs}')
    hoja = load_workbook(BytesIO(resp.data))['Todos Entregados']
    assert {f[0] for f in hoja.iter_rows(min_row=2, values_only=True)} == esperados


def test_botones_de_exportar_llevan_el_anio(admin_client, dos_anios):
    assert f'vista=pendientes&amp;anioCert={ANTES}' in _detalle(
        admin_client, dos_anios, f'?anioCert={ANTES}')
    # «Todos» debe viajar vacío: ausente significaría año en curso.
    assert 'vista=pendientes&amp;anioCert="' in _detalle(admin_client, dos_anios, '?anioCert=')


def test_centros_ver_es_solo_lectura(client, operador, centro):
    db.session.add(PermisoUsuario(user_id=operador.id, permiso='centros.ver'))
    db.session.commit()
    client.post('/auth/login', data={'username': operador.username, 'password': 'pass12345'})
    listado = client.get('/centros/').get_data(as_text=True)
    assert 'href="/centros/"' in listado, 'falta Centros en el menú'
    for accion in (f'/centros/{centro.id}/edit', f'/centros/{centro.id}/delete',
                   '/centros/create', '/centros/importar'):
        assert accion not in listado, accion
    for url in (f'/centros/{centro.id}/detail', '/centros/export/excel',
                f'/centros/{centro.id}/export/excel'):
        assert client.get(url).status_code == 200, url
    for url in ('/centros/create', '/centros/importar', f'/centros/{centro.id}/edit',
                f'/centros/{centro.id}/objetivos', '/centros/objetivos/importar'):
        assert client.get(url).status_code == 302, url
    assert client.post(f'/centros/{centro.id}/delete').status_code == 302
    db.session.refresh(centro)
    assert centro.activo, 'solo ver no puede desactivar'
