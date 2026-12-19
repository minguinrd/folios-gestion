"""Filtros de búsqueda del listado de Entregas y Devoluciones."""
from datetime import date

import pytest

from app.extensions import db
from app.models.centro import Centro
from app.models.devolucion_folio import DevolucionFolio
from app.models.entrega_folio import EntregaFolio
from app.services.movimientos import agrupar_sin_encabezado
from tests.conftest import make_folio


def _centro(nombre):
    c = Centro(name=nombre, telefono='5555555', direccion='Calle 1',
               activo=True)
    db.session.add(c)
    db.session.flush()
    return c


@pytest.fixture()
def escenario(app, tipo, operador):
    """Dos entregas y dos devoluciones: folios 1000/2000, centros A/B,
    fechas 2026-03-01 / 2026-06-15 (devoluciones 03-10 / 06-20)."""
    centro_a = _centro('Centro A')
    centro_b = _centro('Centro B')
    f1 = make_folio(tipo, numero=1000, estado='entregado')
    f2 = make_folio(tipo, numero=2000, estado='entregado')
    db.session.add_all([
        EntregaFolio(folio_id=f1.id, fechaEntrega=date(2026, 3, 1),
                     centroId=centro_a.id, userId=operador.id),
        EntregaFolio(folio_id=f2.id, fechaEntrega=date(2026, 6, 15),
                     centroId=centro_b.id, userId=operador.id),
        DevolucionFolio(folio_id=f1.id, fechaDevolucion=date(2026, 3, 10),
                        centroId=centro_a.id, userId=operador.id),
        DevolucionFolio(folio_id=f2.id, fechaDevolucion=date(2026, 6, 20),
                        centroId=centro_b.id, userId=operador.id),
    ])
    agrupar_sin_encabezado()  # una entrega/devolución por fila del listado
    db.session.commit()
    return {'centro_a': centro_a, 'centro_b': centro_b}


def _pagina(client, url):
    resp = client.get(url)
    assert resp.status_code == 200
    return resp.get_data(as_text=True)


# El listado muestra una fila por entrega/devolución (no por folio): cada fila
# del escenario se reconoce por su fecha (entregas 01/03 y 15/06; devoluciones
# 10/03 y 20/06). Buscar un número trae la entrega que contiene ese folio.
class TestEntregasFiltros:
    def test_sin_filtros_muestra_todo(self, auth_client, escenario):
        body = _pagina(auth_client, '/entregas/')
        assert '01/03/2026' in body and '15/06/2026' in body

    def test_busqueda_por_folio(self, auth_client, escenario):
        body = _pagina(auth_client, '/entregas/?busqueda=100')
        assert '01/03/2026' in body
        assert '15/06/2026' not in body

    def test_busqueda_sin_resultados(self, auth_client, escenario):
        body = _pagina(auth_client, '/entregas/?busqueda=9999')
        assert 'No hay entregas registradas' in body

    def test_filtro_por_centro(self, auth_client, escenario):
        body = _pagina(auth_client, f"/entregas/?centroId={escenario['centro_b'].id}")
        assert '15/06/2026' in body
        assert '01/03/2026' not in body

    def test_filtro_rango_fechas(self, auth_client, escenario):
        body = _pagina(auth_client, '/entregas/?desde=2026-06-01&hasta=2026-06-30')
        assert '15/06/2026' in body
        assert '01/03/2026' not in body

    def test_filtro_fecha_desde_excluye_anteriores(self, auth_client, escenario):
        body = _pagina(auth_client, '/entregas/?desde=2026-04-01')
        assert '15/06/2026' in body
        assert '01/03/2026' not in body

    def test_filtros_combinados_sin_resultados(self, auth_client, escenario):
        # Centro A + rango que solo cubre junio + folio 2000: sin resultados.
        body = _pagina(
            auth_client,
            f"/entregas/?centroId={escenario['centro_a'].id}"
            '&desde=2026-06-01&busqueda=2000')
        assert 'No hay entregas registradas' in body

    def test_filtros_combinados_con_resultado(self, auth_client, escenario):
        body = _pagina(
            auth_client,
            f"/entregas/?centroId={escenario['centro_b'].id}"
            '&hasta=2026-06-30&busqueda=2000')
        assert '15/06/2026' in body
        assert '01/03/2026' not in body

    def test_fecha_invalida_se_ignora(self, auth_client, escenario):
        body = _pagina(auth_client, '/entregas/?desde=basura')
        assert '01/03/2026' in body and '15/06/2026' in body


class TestDevolucionesFiltros:
    def test_busqueda_por_folio(self, auth_client, escenario):
        body = _pagina(auth_client, '/devoluciones/?busqueda=200')
        assert '20/06/2026' in body
        assert '10/03/2026' not in body

    def test_filtro_por_centro(self, auth_client, escenario):
        body = _pagina(auth_client, f"/devoluciones/?centroId={escenario['centro_a'].id}")
        assert '10/03/2026' in body
        assert '20/06/2026' not in body

    def test_filtro_rango_fechas(self, auth_client, escenario):
        body = _pagina(auth_client, '/devoluciones/?desde=2026-06-01&hasta=2026-06-30')
        assert '20/06/2026' in body
        assert '10/03/2026' not in body

    def test_sin_filtros_muestra_todo(self, auth_client, escenario):
        body = _pagina(auth_client, '/devoluciones/')
        assert '10/03/2026' in body and '20/06/2026' in body


def test_comodines_de_like_no_traen_todo(auth_client, escenario):
    """«%» o «_» en la búsqueda eran comodines de LIKE y listaban todos los folios."""
    for url in ('/entregas/?busqueda=%25', '/entregas/?busqueda=_',
                '/devoluciones/?busqueda=%25', '/folios/?busqueda=%25&anioCert=',
                '/folios/transferencias?busqueda=%25'):
        body = _pagina(auth_client, url)
        assert '>1000<' not in body and '>2000<' not in body, url
        assert 'data-href=' not in body, url  # ninguna fila de entrega/devolución
    items = auth_client.get('/entregas/api/folios-disponibles?q=%25').get_json()
    assert items == []
