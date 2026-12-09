"""Listado de datos de defunción con filtros y exports Excel/PDF."""

from io import BytesIO

import pytest
from openpyxl import load_workbook

from app.extensions import db
from app.models.defuncion_dato import DefuncionDato
from app.models.tipo_certificado import TipoCertificado
from tests.conftest import make_folio

COLUMNAS = ['Folio', 'Año', 'Tipo', 'Centro', 'Estado', 'Nulo', 'Edad',
            'Pregunta 14', 'Capturado por', 'Actualizado']


@pytest.fixture()
def datos(app, tipo, operador):
    """Defunciones con captura: 1 (45, Sí), 2 (60, No), 3 pendiente; Nacimientos 9."""
    tipo.captura_defuncion = True
    otro = TipoCertificado(name='Nacimientos')
    db.session.add(otro)
    db.session.flush()
    f1 = make_folio(tipo, numero=1)
    f2 = make_folio(tipo, numero=2)
    make_folio(tipo, numero=3)
    make_folio(otro, numero=9, rangoId=2)
    db.session.add_all([
        DefuncionDato(folio_id=f1.id, edad=45, pregunta14=True, user_id=operador.id),
        DefuncionDato(folio_id=f2.id, edad=60, pregunta14=False, user_id=operador.id),
    ])
    db.session.commit()


def _numeros(html):
    import re
    return sorted(int(n) for n in re.findall(r'data-folio="(\d+)"', html))


def test_listado_solo_tipos_con_captura(auth_client, datos):
    html = auth_client.get('/defunciones/').get_data(as_text=True)
    assert _numeros(html) == [1, 2, 3]


@pytest.mark.parametrize('filtro, esperado', [
    ('captura=pendiente', [3]), ('captura=capturado', [1, 2]),
    ('pregunta14=si', [1]), ('pregunta14=no', [2]), ('busqueda=2', [2]),
])
def test_filtros(auth_client, datos, filtro, esperado):
    html = auth_client.get(f'/defunciones/?{filtro}').get_data(as_text=True)
    assert _numeros(html) == esperado


def test_listado_muestra_botones_segun_permiso(auth_client, datos):
    html = auth_client.get('/defunciones/').get_data(as_text=True)
    assert '/defunciones/capturar' in html
    assert '/defunciones/importar' not in html  # operador: sin defunciones.importar


def test_export_excel_columnas_y_valores(auth_client, datos):
    resp = auth_client.get('/defunciones/export/excel')
    assert resp.status_code == 200
    ws = load_workbook(BytesIO(resp.data)).active
    filas = list(ws.values)
    assert list(filas[0]) == COLUMNAS
    uno = filas[1]
    assert uno[0] == 1 and uno[6] == 45 and uno[7] == 'Sí' and uno[8] == 'operador'
    assert filas[3][6] in (None, '')  # pendiente: sin edad
    assert len(filas) == 4


def test_export_excel_respeta_filtros(auth_client, datos):
    resp = auth_client.get('/defunciones/export/excel?pregunta14=no')
    filas = list(load_workbook(BytesIO(resp.data)).active.values)
    assert [f[0] for f in filas[1:]] == [2]


def test_export_pdf_sobre_tope_redirige(auth_client, app, datos):
    app.config['REPORTE_PDF_MAX_FILAS'] = 1
    resp = auth_client.get('/defunciones/export/pdf')
    assert resp.status_code == 302
    assert '/defunciones/' in resp.headers['Location']


def test_reportes_export_sin_cambios(auth_client, datos):
    from app.reportes import COLUMNAS_REPORTE
    resp = auth_client.get('/reportes/export/excel')
    filas = list(load_workbook(BytesIO(resp.data)).active.values)
    assert list(filas[0]) == COLUMNAS_REPORTE


def test_listado_requiere_login(client):
    assert client.get('/defunciones/').status_code == 302


def test_tipo_desactivado_conserva_datos_capturados_en_listado_y_excel(auth_client, datos, tipo):
    """Apagar la captura no esconde lo ya capturado (sí los pendientes)."""
    tipo.captura_defuncion = False
    db.session.commit()
    html = auth_client.get('/defunciones/').get_data(as_text=True)
    assert _numeros(html) == [1, 2]
    filas = list(load_workbook(BytesIO(
        auth_client.get('/defunciones/export/excel').data)).active.values)
    assert [f[0] for f in filas[1:]] == [1, 2]
