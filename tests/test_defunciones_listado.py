"""Listado de datos de defunción con filtros y exports Excel/PDF."""

from io import BytesIO

import pytest
from openpyxl import load_workbook

from app.extensions import db
from app.models.defuncion_dato import DefuncionDato
from app.models.tipo_certificado import TipoCertificado
from tests.conftest import make_folio, tabla_excel

COLUMNAS = ['Folio', 'Año', 'Tipo', 'Centro', 'Edad',
            'Pregunta 14', 'Pregunta 22', 'Capturado por', 'Actualizado']


@pytest.fixture()
def datos(app, tipo, operador):
    """Defunciones con captura: 1 (45, opción 1), 2 (60, opción 5), 3 pendiente; Nacimientos 9."""
    tipo.captura_defuncion = True
    otro = TipoCertificado(name='Nacimientos')
    db.session.add(otro)
    db.session.flush()
    f1 = make_folio(tipo, numero=1)
    f2 = make_folio(tipo, numero=2)
    make_folio(tipo, numero=3)
    make_folio(otro, numero=9, rangoId=2)
    db.session.add_all([
        DefuncionDato(folio_id=f1.id, edad=45, pregunta14=1, user_id=operador.id),
        DefuncionDato(folio_id=f2.id, edad=60, pregunta14=5, user_id=operador.id),
    ])
    db.session.commit()


def _numeros(html):
    import re
    return sorted(int(n) for n in re.findall(r'data-folio="(\d+)"', html))


def test_listado_solo_capturados(admin_client, datos):
    html = admin_client.get('/defunciones/').get_data(as_text=True)
    assert _numeros(html) == [1, 2]  # el 3 está pendiente
    assert 'id="captura"' not in html
    assert '<th>Estado</th>' not in html and '<th>Nulo</th>' not in html


def test_filtro_captura_ignorado(admin_client, datos):
    html = admin_client.get('/defunciones/?captura=pendiente').get_data(as_text=True)
    assert _numeros(html) == [1, 2]


@pytest.mark.parametrize('filtro, esperado', [
    ('pregunta14=1', [1]), ('pregunta14=5', [2]), ('busqueda=2', [2]),
])
def test_filtros(admin_client, datos, filtro, esperado):
    html = admin_client.get(f'/defunciones/?{filtro}').get_data(as_text=True)
    assert _numeros(html) == esperado


def test_listado_muestra_botones_segun_permiso(client, operador, datos):
    from app.models.permiso_usuario import PermisoUsuario
    db.session.add(PermisoUsuario(user_id=operador.id, permiso='defunciones.capturar'))
    db.session.commit()
    client.post('/auth/login', data={'username': operador.username, 'password': 'pass12345'})
    html = client.get('/defunciones/').get_data(as_text=True)
    assert '/defunciones/capturar' in html
    assert '/defunciones/importar' not in html  # solo tiene defunciones.capturar


def test_listado_admin_muestra_capturar_e_importar(admin_client, datos):
    html = admin_client.get('/defunciones/').get_data(as_text=True)
    assert '/defunciones/capturar' in html and '/defunciones/importar' in html


def test_export_excel_columnas_y_valores(admin_client, datos):
    resp = admin_client.get('/defunciones/export/excel')
    assert resp.status_code == 200
    ws = load_workbook(BytesIO(resp.data)).active
    filas = tabla_excel(ws)
    assert list(filas[0]) == COLUMNAS
    uno = filas[1]
    assert uno[0] == 1 and uno[4] == 45 and uno[5] == 'El Embarazo' and not uno[6] and uno[7] == 'operador'
    assert len(filas) == 3  # el pendiente no se exporta


def test_export_excel_respeta_filtros(admin_client, datos):
    resp = admin_client.get('/defunciones/export/excel?pregunta14=5')
    filas = tabla_excel(load_workbook(BytesIO(resp.data)).active)
    assert [f[0] for f in filas[1:]] == [2]


def test_export_pdf_sobre_tope_redirige(admin_client, app, datos):
    app.config['REPORTE_PDF_MAX_FILAS'] = 1
    resp = admin_client.get('/defunciones/export/pdf')
    assert resp.status_code == 302
    assert '/defunciones/' in resp.headers['Location']


def test_reportes_export_sin_cambios(admin_client, datos):
    from app.reportes import COLUMNAS_REPORTE
    resp = admin_client.get('/reportes/export/excel')
    filas = tabla_excel(load_workbook(BytesIO(resp.data)).active)
    assert list(filas[0]) == COLUMNAS_REPORTE


def test_listado_requiere_login(client):
    assert client.get('/defunciones/').status_code == 302


def test_tipo_desactivado_conserva_datos_capturados_en_listado_y_excel(admin_client, datos, tipo):
    """Apagar la captura no esconde lo ya capturado."""
    tipo.captura_defuncion = False
    db.session.commit()
    html = admin_client.get('/defunciones/').get_data(as_text=True)
    assert _numeros(html) == [1, 2]
    filas = tabla_excel(load_workbook(BytesIO(
        admin_client.get('/defunciones/export/excel').data)).active)
    assert [f[0] for f in filas[1:]] == [1, 2]


def test_listado_muestra_etiqueta_y_filtro_con_las_6_opciones(admin_client, datos):
    html = admin_client.get('/defunciones/').get_data(as_text=True)
    assert 'El Embarazo' in html
    assert 'No estuvo embarazada durante los 11 meses previos a la muerte' in html
    for codigo in range(1, 7):
        assert f'<option value="{codigo}"' in html
    assert admin_client.get('/defunciones/?pregunta14=9').status_code == 200  # ignorado
