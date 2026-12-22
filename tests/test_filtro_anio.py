"""Año por defecto en los listados: ausente = año en curso, vacío = todos.

Con los años acumulándose, abrir Folios/Reportes/Defunciones/Entregas/
Devoluciones/Recepción sin filtro ya no trae todo el histórico. El select
manda `anioCert=` (vacío) cuando se elige «Todos», así que ausente y vacío
se distinguen y los enlaces viejos con `anioCert=` conservan su sentido.
"""
from datetime import date

import pytest

from app.extensions import db
from app.models.centro import Centro
from app.models.devolucion_folio import DevolucionFolio
from app.models.entrega_folio import EntregaFolio
from app.models.recepcion_folio import RecepcionFolio
from app.services.queries import anio_solicitado
from app.services.movimientos import agrupar_sin_encabezado
from tests.conftest import make_folio

HOY = date.today().year
ANTES = HOY - 1


def _pagina(client, url):
    resp = client.get(url)
    assert resp.status_code == 200
    return resp.get_data(as_text=True)


# ---------------------------------------------------------------- el helper

class TestAnioSolicitado:
    def _con(self, app, query, **kw):
        with app.test_request_context(query):
            return anio_solicitado(**kw)

    def test_ausente_es_el_anio_en_curso(self, app):
        assert self._con(app, '/') == HOY

    def test_vacio_es_todos(self, app):
        assert self._con(app, '/?anioCert=') is None

    def test_solo_espacios_es_todos(self, app):
        assert self._con(app, '/?anioCert=%20') is None

    def test_numero_explicito(self, app):
        assert self._con(app, f'/?anioCert={ANTES}') == ANTES

    def test_basura_cae_al_anio_en_curso(self, app):
        assert self._con(app, '/?anioCert=abc') == HOY



# -------------------------------------------------------------------- Folios

@pytest.fixture()
def dos_anios(app, tipo):
    make_folio(tipo, anio=ANTES, numero=111, rangoId=1)
    make_folio(tipo, anio=HOY, numero=222, rangoId=2)
    db.session.commit()


class TestFolios:
    def test_por_defecto_solo_el_anio_en_curso(self, auth_client, dos_anios):
        html = _pagina(auth_client, '/folios/')
        assert '222' in html and '111' not in html

    def test_todos_trae_ambos(self, auth_client, dos_anios):
        html = _pagina(auth_client, '/folios/?anioCert=')
        assert '222' in html and '111' in html

    def test_anio_explicito(self, auth_client, dos_anios):
        html = _pagina(auth_client, f'/folios/?anioCert={ANTES}')
        assert '111' in html and '222' not in html

    def test_buscar_un_numero_sigue_en_el_anio_en_curso(self, auth_client, dos_anios):
        html = _pagina(auth_client, '/folios/?busqueda=111')
        assert f'<option value="{HOY}" selected>' in html
        assert '111' not in html.split('<tbody')[-1]

    def test_buscar_con_todos_encuentra_otro_anio(self, auth_client, dos_anios):
        assert '111' in _pagina(auth_client, '/folios/?busqueda=111&anioCert=').split('<tbody')[-1]

    def test_buscar_con_anio_explicito_lo_respeta(self, auth_client, dos_anios):
        html = _pagina(auth_client, f'/folios/?busqueda=111&anioCert={HOY}')
        assert 'Sin resultados' in html or '111' not in html.split('<tbody')[-1]

    def test_el_select_marca_el_anio_en_curso(self, auth_client, dos_anios):
        html = _pagina(auth_client, '/folios/')
        assert f'<option value="{HOY}" selected>' in html

    def test_el_select_marca_todos_con_vacio(self, auth_client, dos_anios):
        html = _pagina(auth_client, '/folios/?anioCert=')
        assert '<option value="" selected>Todos</option>' in html

    def test_export_excel_sigue_el_mismo_filtro(self, auth_client, dos_anios):
        r = auth_client.get('/folios/export/excel')
        assert f'folios_{HOY}.xlsx' in r.headers['Content-Disposition']
        r = auth_client.get('/folios/export/excel?anioCert=')
        assert 'folios_todos.xlsx' in r.headers['Content-Disposition']


# ------------------------------------------------------------------ Reportes

class TestReportes:
    def test_api_por_defecto_solo_el_anio_en_curso(self, auth_client, dos_anios):
        datos = auth_client.get('/reportes/api/data').get_json()
        assert {f['folio'] for f in datos['folios']} == {222}

    def test_api_vacio_es_todos(self, auth_client, dos_anios):
        datos = auth_client.get('/reportes/api/data?anioCert=').get_json()
        assert {f['folio'] for f in datos['folios']} == {111, 222}

    def test_pagina_preselecciona_el_anio_en_curso(self, auth_client, dos_anios):
        html = _pagina(auth_client, '/reportes/')
        assert f'<option value="{HOY}" selected>' in html

    def test_export_excel_por_defecto(self, auth_client, dos_anios):
        r = auth_client.get('/reportes/export/excel')
        assert f'folios_{HOY}.xlsx' in r.headers['Content-Disposition']

    def test_el_js_manda_el_anio_aunque_este_vacio(self):
        # Si omitiera `anioCert=` vacío, «Todos» se convertiría en el año
        # en curso al llegar al servidor.
        with open('app/static/js/reports.js', encoding='utf-8') as f:
            codigo = f.read()
        assert "params.set('anioCert', fd.get('anioCert') ?? '')" in codigo
        assert "if (fd.get('anioCert')) params.set('anioCert'" not in codigo


# --------------------------------------------------------------- Defunciones

class TestDefunciones:
    @pytest.fixture()
    def con_captura(self, app, tipo, operador):
        # El listado BIRMM solo muestra folios capturados (con edad).
        from app.models.defuncion_dato import DefuncionDato
        tipo.captura_defuncion = True
        for f in (make_folio(tipo, anio=ANTES, numero=111, rangoId=1),
                  make_folio(tipo, anio=HOY, numero=222, rangoId=2)):
            db.session.add(DefuncionDato(folio_id=f.id, edad=30, pregunta14=1,
                                         user_id=operador.id))
        db.session.commit()

    def test_por_defecto_solo_el_anio_en_curso(self, admin_client, con_captura):
        html = _pagina(admin_client, '/defunciones/')
        assert '222' in html and '111' not in html

    def test_todos(self, admin_client, con_captura):
        html = _pagina(admin_client, '/defunciones/?anioCert=')
        assert '222' in html and '111' in html

    def test_buscar_numero_sigue_en_el_anio_en_curso(self, admin_client, con_captura):
        html = _pagina(admin_client, '/defunciones/?busqueda=111')
        assert f'<option value="{HOY}" selected>' in html
        assert '111' in _pagina(admin_client, '/defunciones/?busqueda=111&anioCert=')


# ------------------------------------------------- Entregas y Devoluciones

@pytest.fixture()
def movimientos(app, tipo, operador):
    c = Centro(name='Centro A', telefono='5555555', direccion='Calle 1', activo=True)
    db.session.add(c)
    db.session.flush()
    viejo = make_folio(tipo, anio=ANTES, numero=111, estado='entregado', rangoId=1)
    nuevo = make_folio(tipo, anio=HOY, numero=222, estado='entregado', rangoId=2)
    db.session.add_all([
        EntregaFolio(folio_id=viejo.id, fechaEntrega=date(ANTES, 5, 1),
                     centroId=c.id, userId=operador.id),
        EntregaFolio(folio_id=nuevo.id, fechaEntrega=date(HOY, 1, 2),
                     centroId=c.id, userId=operador.id),
        DevolucionFolio(folio_id=viejo.id, fechaDevolucion=date(ANTES, 5, 9),
                        centroId=c.id, userId=operador.id),
        DevolucionFolio(folio_id=nuevo.id, fechaDevolucion=date(HOY, 1, 9),
                        centroId=c.id, userId=operador.id),
    ])
    agrupar_sin_encabezado()  # una fila del listado por entrega/devolución
    db.session.commit()


# El listado muestra encabezados (no folios): cada fila se reconoce por su fecha.
NUEVO = {'entregas': f'02/01/{HOY}', 'devoluciones': f'09/01/{HOY}'}
VIEJO = {'entregas': f'01/05/{ANTES}', 'devoluciones': f'09/05/{ANTES}'}


@pytest.mark.parametrize('ruta', ['entregas', 'devoluciones'])
class TestMovimientos:
    def test_por_defecto_solo_el_anio_en_curso(self, auth_client, movimientos, ruta):
        html = _pagina(auth_client, f'/{ruta}/')
        assert NUEVO[ruta] in html and VIEJO[ruta] not in html

    def test_todos(self, auth_client, movimientos, ruta):
        html = _pagina(auth_client, f'/{ruta}/?anioCert=')
        assert NUEVO[ruta] in html and VIEJO[ruta] in html

    def test_anio_explicito(self, auth_client, movimientos, ruta):
        html = _pagina(auth_client, f'/{ruta}/?anioCert={ANTES}')
        assert VIEJO[ruta] in html and NUEVO[ruta] not in html

    def test_buscar_numero_sigue_en_el_anio_en_curso(self, auth_client, movimientos, ruta):
        html = _pagina(auth_client, f'/{ruta}/?busqueda=111')
        assert f'<option value="{HOY}" selected>' in html
        assert VIEJO[ruta] in _pagina(auth_client, f'/{ruta}/?busqueda=111&anioCert=')

    def test_un_rango_de_fechas_no_cambia_el_anio(self, auth_client, movimientos, ruta):
        desde = f'01/01/{ANTES}'
        hasta = f'31/12/{ANTES}'
        html = _pagina(auth_client, f'/{ruta}/?desde={desde}&hasta={hasta}')
        assert f'<option value="{HOY}" selected>' in html
        html = _pagina(auth_client, f'/{ruta}/?desde={desde}&hasta={hasta}&anioCert=')
        assert VIEJO[ruta] in html and NUEVO[ruta] not in html

    def test_el_select_aparece(self, auth_client, movimientos, ruta):
        html = _pagina(auth_client, f'/{ruta}/')
        assert f'<option value="{HOY}" selected>' in html


@pytest.mark.parametrize('ruta', ['entregas', 'devoluciones'])
def test_filtra_por_el_anio_del_folio(auth_client, tipo, operador, centro, ruta):
    """Folios del año siguiente entregados y devueltos en diciembre: salen en el año del folio."""
    f = make_folio(tipo, anio=HOY + 1, numero=333, estado='devuelto')
    db.session.add_all([
        EntregaFolio(folio_id=f.id, fechaEntrega=date(HOY, 12, 1),
                     centroId=centro.id, userId=operador.id),
        DevolucionFolio(folio_id=f.id, fechaDevolucion=date(HOY, 12, 1),
                        centroId=centro.id, userId=operador.id)])
    agrupar_sin_encabezado()
    db.session.commit()
    assert f'01/12/{HOY}' in _pagina(auth_client, f'/{ruta}/?anioCert={HOY + 1}')
    assert f'01/12/{HOY}' not in _pagina(auth_client, f'/{ruta}/?anioCert={HOY}')


# ----------------------------------------------------------------- Recepción

class TestRecepcion:
    @pytest.fixture()
    def recepciones(self, app, tipo, operador):
        db.session.add_all([
            RecepcionFolio(fecha=date(ANTES, 3, 1), anioCert=ANTES, tipoCert_id=tipo.id,
                           folioInicial=1000, folioFinal=1049, rangoId=1, userId=operador.id),
            RecepcionFolio(fecha=date(HOY, 3, 1), anioCert=HOY, tipoCert_id=tipo.id,
                           folioInicial=2000, folioFinal=2049, rangoId=2, userId=operador.id),
        ])
        db.session.commit()

    def test_por_defecto_solo_el_anio_en_curso(self, admin_client, recepciones):
        html = _pagina(admin_client, '/recepcion/')
        assert '2000' in html and '1000' not in html

    def test_todos(self, admin_client, recepciones):
        html = _pagina(admin_client, '/recepcion/?anioCert=')
        assert '2000' in html and '1000' in html

    def test_anio_explicito(self, admin_client, recepciones):
        html = _pagina(admin_client, f'/recepcion/?anioCert={ANTES}')
        assert '1000' in html and '2000' not in html

    def test_el_select_aparece(self, admin_client, recepciones):
        html = _pagina(admin_client, '/recepcion/')
        assert f'<option value="{HOY}" selected>' in html


# ------------------------------------------------------------ Botón Limpiar

class TestBotonLimpiar:
    """El defecto es el año en curso: solo lo que se aparta de él es un filtro."""

    def test_oculto_sin_filtros(self, auth_client, dos_anios):
        assert 'id="limpiar-filtros"' not in _pagina(auth_client, '/folios/')

    def test_oculto_con_el_anio_en_curso_explicito(self, auth_client, dos_anios):
        assert 'id="limpiar-filtros"' not in _pagina(auth_client, f'/folios/?anioCert={HOY}')

    def test_visible_con_todos(self, auth_client, dos_anios):
        assert 'id="limpiar-filtros"' in _pagina(auth_client, '/folios/?anioCert=')

    def test_visible_con_otro_anio(self, auth_client, dos_anios):
        assert 'id="limpiar-filtros"' in _pagina(auth_client, f'/folios/?anioCert={ANTES}')

    def test_otros_filtros_siguen_contando(self, auth_client, dos_anios):
        assert 'id="limpiar-filtros"' in _pagina(auth_client, f'/folios/?anioCert={HOY}&estado=disponible')
