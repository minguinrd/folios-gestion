"""Diseño de las exportaciones Excel: el mismo membrete e impresión que los PDF."""

from io import BytesIO

import pytest
from openpyxl import load_workbook
from PIL import Image

from app.extensions import db
from app.models.marca import get_marca
from tests.conftest import FILA_ENCABEZADO, make_folio


def _hoja(client, url='/reportes/export/excel'):
    resp = client.get(url)
    assert resp.status_code == 200
    return load_workbook(BytesIO(resp.data)).active


def test_membrete_e_impresion_en_carta(admin_client, tipo):
    marca = get_marca()
    marca.institucion, marca.departamento = '=1+1', 'Salud & Datos'
    make_folio(tipo, numero=1)
    db.session.commit()
    ws = _hoja(admin_client)
    assert [ws.cell(f, 1).value for f in (1, 2, 3)] == [
        '=1+1', 'Salud & Datos', 'Reporte de Folios - Año 2026']
    assert ws['A1'].data_type == 's', 'la institución no debe quedar como fórmula'
    assert ws['A4'].value.startswith('Generado: ')
    assert (int(ws.page_setup.paperSize), ws.page_setup.orientation) == (1, 'landscape')
    assert ws.freeze_panes == f'A{FILA_ENCABEZADO + 1}'
    assert ws.auto_filter.ref == f'A{FILA_ENCABEZADO}:N{FILA_ENCABEZADO + 1}'
    assert ws.print_title_rows == f'${FILA_ENCABEZADO}:${FILA_ENCABEZADO}'


@pytest.mark.parametrize('formato', ['PNG', 'JPEG', 'WEBP'])
def test_logo_se_incrusta_en_cada_hoja(admin_client, centro, formato):
    datos = BytesIO()
    Image.new('RGB', (900, 300), 'navy').save(datos, formato)
    get_marca().logo = datos.getvalue()
    db.session.commit()
    wb = load_workbook(BytesIO(admin_client.get(f'/centros/{centro.id}/export/excel').data))
    assert [len(ws._images) for ws in wb] == [1, 1, 1]
    assert wb.active['B1'].value, 'con logo el texto empieza a su derecha'


def test_logo_ilegible_no_impide_exportar(admin_client):
    get_marca().logo = b'no es una imagen'
    db.session.commit()
    assert not _hoja(admin_client)._images


def test_plantilla_de_importacion_sin_membrete(admin_client):
    ws = _hoja(admin_client, '/folios/plantilla')
    assert ws['A1'].value == 'folio'
