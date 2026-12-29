"""Dashboard: filtro por año (defecto = año en curso) y por centro de salud.

Mismas reglas que los listados (`anio_solicitado`): `anioCert` ausente = año en
curso, vacío = todos. El centro es el de la entrega del folio, igual que en
Reportes: con un centro elegido «Disponibles» es 0 porque un folio disponible
aún no se entregó a nadie.
"""
import re
from datetime import date

import pytest

from app.extensions import db
from app.models.centro import Centro
from app.models.devolucion_folio import DevolucionFolio
from app.models.entrega_folio import EntregaFolio
from tests.conftest import make_folio

HOY = date.today().year
ANTES = HOY - 1


def _centro(nombre):
    c = Centro(name=nombre, telefono='5555555', direccion='Calle 1', activo=True)
    db.session.add(c)
    db.session.flush()
    return c


@pytest.fixture()
def escenario(app, tipo, operador):
    """Año en curso: 2 entregados a A, 1 entregado a B, 1 devuelto de A, 1 disponible.
    Año anterior: 1 entregado a A."""
    a, b = _centro('Centro A'), _centro('Centro B')
    n = iter(range(100, 200))
    a1 = make_folio(tipo, anio=HOY, numero=next(n), estado='entregado', rangoId=1)
    a2 = make_folio(tipo, anio=HOY, numero=next(n), estado='entregado', rangoId=1)
    b1 = make_folio(tipo, anio=HOY, numero=next(n), estado='entregado', rangoId=1)
    a3 = make_folio(tipo, anio=HOY, numero=next(n), estado='devuelto', rangoId=1)
    make_folio(tipo, anio=HOY, numero=next(n), estado='disponible', rangoId=1)
    viejo = make_folio(tipo, anio=ANTES, numero=next(n), estado='entregado', rangoId=2)
    db.session.add_all([
        EntregaFolio(folio_id=a1.id, fechaEntrega=date(HOY, 1, 5), centroId=a.id, userId=operador.id),
        EntregaFolio(folio_id=a2.id, fechaEntrega=date(HOY, 2, 5), centroId=a.id, userId=operador.id),
        EntregaFolio(folio_id=b1.id, fechaEntrega=date(HOY, 2, 6), centroId=b.id, userId=operador.id),
        EntregaFolio(folio_id=a3.id, fechaEntrega=date(HOY, 3, 1), centroId=a.id, userId=operador.id),
        EntregaFolio(folio_id=viejo.id, fechaEntrega=date(ANTES, 6, 1), centroId=a.id, userId=operador.id),
        DevolucionFolio(folio_id=a3.id, fechaDevolucion=date(HOY, 3, 9), centroId=a.id, userId=operador.id),
    ])
    db.session.commit()
    return {'a': a, 'b': b}


def _kpi(html, etiqueta):
    m = re.search(r'aria-label="%s: (\d+)\.' % re.escape(etiqueta), html)
    assert m, f'no hay tarjeta {etiqueta}'
    return int(m.group(1))


def _disponibles(html):
    """(total, {tipo_id: cantidad}) de la sección «Folios disponibles»."""
    total = int(re.search(r'id="disponibles-total"[^>]*>(\d+)<', html).group(1))
    por_tipo = {int(i): int(n) for i, n in re.findall(
        r'data-tipo-id="(\d+)".*?<span class="talonario-cantidad[^"]*">(\d+)</span>', html, re.S)}
    return total, por_tipo


def _pagina(client, url=''):
    resp = client.get('/dashboard/' + url)
    assert resp.status_code == 200
    return resp.get_data(as_text=True)


class TestKpis:
    def test_por_defecto_solo_el_anio_en_curso(self, auth_client, escenario):
        html = _pagina(auth_client)
        assert _kpi(html, 'Total folios') == 5
        assert _disponibles(html)[0] == 1

    def test_todos_los_anios(self, auth_client, escenario):
        html = _pagina(auth_client, '?anioCert=')
        assert _kpi(html, 'Total folios') == 6

    def test_otro_anio(self, auth_client, escenario):
        html = _pagina(auth_client, f'?anioCert={ANTES}')
        assert _kpi(html, 'Total folios') == 1

    def test_centro(self, auth_client, escenario):
        html = _pagina(auth_client, f"?centroId={escenario['a'].id}")
        assert _kpi(html, 'Total folios') == 3        # a1, a2, a3 del año en curso
        assert _kpi(html, 'Entregados') == 2
        assert _kpi(html, 'Devueltos') == 1
        assert _disponibles(html)[0] == 0

    def test_centro_y_todos_los_anios(self, auth_client, escenario):
        html = _pagina(auth_client, f"?anioCert=&centroId={escenario['a'].id}")
        assert _kpi(html, 'Total folios') == 4


class TestControles:
    def test_select_de_anio_con_el_actual_marcado(self, auth_client, escenario):
        html = _pagina(auth_client)
        assert f'<option value="{HOY}" selected>' in html

    def test_select_de_anio_con_todos(self, auth_client, escenario):
        assert '<option value="" selected>Todos</option>' in _pagina(auth_client, '?anioCert=')

    def test_select_de_centro_marca_el_elegido(self, auth_client, escenario):
        b = escenario['b']
        html = _pagina(auth_client, f'?centroId={b.id}')
        assert f'<option value="{b.id}" selected>Centro B</option>' in html

    def test_la_cabecera_dice_que_se_esta_viendo(self, auth_client, escenario):
        def alcance(url=''):
            m = re.search(r'id="dashboard-alcance">(.*?)</span>', _pagina(auth_client, url), re.S)
            return m.group(1)
        assert alcance() == f'Año: {HOY}'
        assert alcance('?anioCert=') == 'Todos los años'
        assert alcance(f"?centroId={escenario['a'].id}") == f'Año: {HOY} · Centro A'

    def test_limpiar_solo_si_hay_filtro(self, auth_client, escenario):
        assert 'id="limpiar-filtros"' not in _pagina(auth_client)
        assert 'id="limpiar-filtros"' in _pagina(auth_client, f"?centroId={escenario['a'].id}")

    def test_el_js_pasa_los_filtros_a_las_apis(self, auth_client, escenario):
        a = escenario['a']
        html = _pagina(auth_client, f'?anioCert=&centroId={a.id}')
        # Chart (anio vacío = por año) y desglose del modal comparten el filtro.
        assert f'/dashboard/api/tendencia?anio=&amp;centroId={a.id}' in html \
            or f'/dashboard/api/tendencia?anio=&centroId={a.id}' in html
        assert 'anioCert=' in html and f'centroId={a.id}' in html


class TestUltimos:
    def test_ultimas_entregas_respetan_centro(self, auth_client, escenario):
        html = _pagina(auth_client, f"?centroId={escenario['b'].id}")
        entregas = html.split('Últimas entregas')[1].split('Últimas devoluciones')[0]
        assert 'Centro B' in entregas and 'Centro A' not in entregas

    def test_ultimas_entregas_respetan_anio(self, auth_client, escenario):
        # El folio del año anterior (numero 105) no aparece con el año en curso.
        entregas = _pagina(auth_client).split('Últimas entregas')[1].split('Últimas devoluciones')[0]
        assert '>105<' not in entregas
        entregas = _pagina(auth_client, f'?anioCert={ANTES}').split('Últimas entregas')[1] \
            .split('Últimas devoluciones')[0]
        assert '>105<' in entregas

    def test_ultimas_devoluciones_respetan_centro(self, auth_client, escenario):
        dev = _pagina(auth_client, f"?centroId={escenario['b'].id}").split('Últimas devoluciones')[1]
        assert 'No hay devoluciones registradas' in dev


class TestApiDesglose:
    def _total(self, resp):
        assert resp.status_code == 200
        return sum(t['cantidad'] for t in resp.get_json()['tipos'])

    def test_por_defecto_anio_en_curso(self, auth_client, escenario):
        assert self._total(auth_client.get('/dashboard/api/folios_por_tipo')) == 5

    def test_todos(self, auth_client, escenario):
        assert self._total(auth_client.get('/dashboard/api/folios_por_tipo?anioCert=')) == 6

    def test_centro(self, auth_client, escenario):
        a = escenario['a'].id
        assert self._total(auth_client.get(f'/dashboard/api/folios_por_tipo?centroId={a}')) == 3

    def test_centro_con_filtro_de_estado(self, auth_client, escenario):
        a = escenario['a'].id
        r = auth_client.get(f'/dashboard/api/folios_por_tipo?centroId={a}&filter=entregado')
        assert self._total(r) == 2


class TestApiTendencia:
    def test_centro_filtra_entregas_y_devoluciones(self, auth_client, escenario):
        a, b = escenario['a'].id, escenario['b'].id
        d = auth_client.get(f'/dashboard/api/tendencia?anio={HOY}&centroId={a}').get_json()
        assert sum(d['entregas']) == 3 and sum(d['devoluciones']) == 1
        d = auth_client.get(f'/dashboard/api/tendencia?anio={HOY}&centroId={b}').get_json()
        assert sum(d['entregas']) == 1 and sum(d['devoluciones']) == 0

    def test_anio_vacio_agrupa_por_anio(self, auth_client, escenario):
        d = auth_client.get('/dashboard/api/tendencia?anio=').get_json()
        assert d['agrupacion'] == 'anio'
        assert d['anio'] is None
        por_anio = dict(zip(d['etiquetas'], d['entregas']))
        assert por_anio[str(ANTES)] == 1 and por_anio[str(HOY)] == 4
        assert d['etiquetas'] == sorted(d['etiquetas'])

    def test_anio_vacio_con_centro(self, auth_client, escenario):
        b = escenario['b'].id
        d = auth_client.get(f'/dashboard/api/tendencia?anio=&centroId={b}').get_json()
        assert sum(d['entregas']) == 1

    def test_con_anio_sigue_siendo_mensual(self, auth_client, escenario):
        d = auth_client.get(f'/dashboard/api/tendencia?anio={HOY}').get_json()
        assert d['agrupacion'] == 'mes' and len(d['etiquetas']) == 12

    def test_anio_ausente_sigue_siendo_el_actual(self, auth_client, escenario):
        d = auth_client.get('/dashboard/api/tendencia').get_json()
        assert d['anio'] == HOY and d['agrupacion'] == 'mes'


# ------------------------------------------------- Tipos de certificado

@pytest.fixture()
def dos_tipos(app, tipo, operador):
    """Defunciones (fixture `tipo`) y Nacimientos, en el año en curso y el anterior.

    Entregas  — Defunciones: ene 2, mar 1 · Nacimientos: ene 1 · Nacimientos año anterior: 1
    Devoluc.  — Defunciones: mar 1 · Nacimientos: mar 2
    """
    from app.models.tipo_certificado import TipoCertificado
    nac = TipoCertificado(name='Nacimientos', color='#198754', activo=True)
    db.session.add(nac)
    db.session.flush()
    c = _centro('Centro A')
    d1 = make_folio(tipo, anio=HOY, numero=301, estado='entregado', rangoId=1)
    d2 = make_folio(tipo, anio=HOY, numero=302, estado='entregado', rangoId=1)
    d3 = make_folio(tipo, anio=HOY, numero=303, estado='devuelto', rangoId=1)
    n1 = make_folio(nac, anio=HOY, numero=401, estado='entregado', rangoId=2)
    n2 = make_folio(nac, anio=HOY, numero=402, estado='devuelto', rangoId=2)
    n3 = make_folio(nac, anio=HOY, numero=403, estado='devuelto', rangoId=2)
    nv = make_folio(nac, anio=ANTES, numero=404, estado='entregado', rangoId=3)
    u = operador.id
    db.session.add_all([
        EntregaFolio(folio_id=d1.id, fechaEntrega=date(HOY, 1, 5), centroId=c.id, userId=u),
        EntregaFolio(folio_id=d2.id, fechaEntrega=date(HOY, 1, 6), centroId=c.id, userId=u),
        EntregaFolio(folio_id=d3.id, fechaEntrega=date(HOY, 3, 1), centroId=c.id, userId=u),
        EntregaFolio(folio_id=n1.id, fechaEntrega=date(HOY, 1, 7), centroId=c.id, userId=u),
        EntregaFolio(folio_id=n2.id, fechaEntrega=date(HOY, 3, 2), centroId=c.id, userId=u),
        EntregaFolio(folio_id=n3.id, fechaEntrega=date(HOY, 3, 3), centroId=c.id, userId=u),
        EntregaFolio(folio_id=nv.id, fechaEntrega=date(ANTES, 6, 1), centroId=c.id, userId=u),
        DevolucionFolio(folio_id=d3.id, fechaDevolucion=date(HOY, 3, 9), centroId=c.id, userId=u),
        DevolucionFolio(folio_id=n2.id, fechaDevolucion=date(HOY, 3, 10), centroId=c.id, userId=u),
        DevolucionFolio(folio_id=n3.id, fechaDevolucion=date(HOY, 3, 11), centroId=c.id, userId=u),
    ])
    db.session.commit()
    return {'def': tipo, 'nac': nac}


class TestTendenciaPorTipo:
    def _get(self, client, qs=''):
        r = client.get(f'/dashboard/api/tendencia?anio={HOY}{qs}')
        assert r.status_code == 200
        return r.get_json()

    def _serie(self, data, nombre):
        return next(t for t in data['por_tipo'] if t['nombre'] == nombre)

    def test_una_serie_por_tipo_con_su_color(self, auth_client, dos_tipos):
        d = self._get(auth_client)
        assert [t['nombre'] for t in d['por_tipo']] == ['Defunciones', 'Nacimientos']
        assert self._serie(d, 'Nacimientos')['color'] == '#198754'
        assert self._serie(d, 'Defunciones')['id'] == dos_tipos['def'].id

    def test_valores_por_mes(self, auth_client, dos_tipos):
        d = self._get(auth_client)
        de, na = self._serie(d, 'Defunciones'), self._serie(d, 'Nacimientos')
        assert de['entregas'][0] == 2 and de['entregas'][2] == 1
        assert na['entregas'][0] == 1 and na['entregas'][2] == 2
        assert de['devoluciones'][2] == 1 and na['devoluciones'][2] == 2
        assert len(de['entregas']) == 12 and len(na['devoluciones']) == 12

    def test_los_totales_siguen_siendo_la_suma_de_los_tipos(self, auth_client, dos_tipos):
        d = self._get(auth_client)
        for metrica in ('entregas', 'devoluciones'):
            suma = [sum(vals) for vals in zip(*(t[metrica] for t in d['por_tipo']))]
            assert d[metrica] == suma

    def test_solo_aparecen_tipos_con_movimientos(self, auth_client, dos_tipos, app):
        from app.models.tipo_certificado import TipoCertificado
        db.session.add(TipoCertificado(name='Sin movimientos', color='#000000', activo=True))
        db.session.commit()
        assert 'Sin movimientos' not in [t['nombre'] for t in self._get(auth_client)['por_tipo']]

    def test_filtro_de_tipo_deja_solo_ese(self, auth_client, dos_tipos):
        d = self._get(auth_client, f"&tipoCert={dos_tipos['nac'].id}")
        assert [t['nombre'] for t in d['por_tipo']] == ['Nacimientos']
        assert sum(d['entregas']) == 3 and sum(d['devoluciones']) == 2

    def test_por_anio_tambien_trae_tipos(self, auth_client, dos_tipos):
        d = auth_client.get('/dashboard/api/tendencia?anio=').get_json()
        assert d['agrupacion'] == 'anio'
        na = self._serie(d, 'Nacimientos')
        assert dict(zip(d['etiquetas'], na['entregas'])) == {str(ANTES): 1, str(HOY): 3}
        assert self._serie(d, 'Defunciones')['entregas'][d['etiquetas'].index(str(ANTES))] == 0


class TestFiltroTipoEnElDashboard:
    def test_kpis(self, auth_client, dos_tipos):
        t = dos_tipos['nac'].id
        html = _pagina(auth_client, f'?tipoCert={t}')
        assert _kpi(html, 'Total folios') == 3          # 401-403 del año en curso
        assert _kpi(html, 'Devueltos') == 2

    def test_select_de_tipo_marca_el_elegido(self, auth_client, dos_tipos):
        t = dos_tipos['nac']
        assert f'<option value="{t.id}" selected>Nacimientos</option>' in _pagina(auth_client, f'?tipoCert={t.id}')

    def test_cabecera_incluye_el_tipo(self, auth_client, dos_tipos):
        t = dos_tipos['nac'].id
        m = re.search(r'id="dashboard-alcance">(.*?)</span>', _pagina(auth_client, f'?tipoCert={t}'), re.S)
        assert m.group(1) == f'Año: {HOY} · Nacimientos'

    def test_desglose_modal_con_tipo(self, auth_client, dos_tipos):
        t = dos_tipos['nac'].id
        datos = auth_client.get(f'/dashboard/api/folios_por_tipo?tipoCert={t}').get_json()['tipos']
        assert [x['nombre'] for x in datos] == ['Nacimientos'] and datos[0]['cantidad'] == 3

    def test_ultimas_entregas_con_tipo(self, auth_client, dos_tipos):
        t = dos_tipos['nac'].id
        entregas = _pagina(auth_client, f'?tipoCert={t}').split('Últimas entregas')[1] \
            .split('Últimas devoluciones')[0]
        assert '>401<' in entregas and '>301<' not in entregas

    def test_el_js_pasa_el_tipo_a_las_apis(self, auth_client, dos_tipos):
        t = dos_tipos['nac'].id
        assert f'tipoCert={t}' in _pagina(auth_client, f'?tipoCert={t}')

    def test_limpiar_con_tipo(self, auth_client, dos_tipos):
        t = dos_tipos['nac'].id
        assert 'id="limpiar-filtros"' in _pagina(auth_client, f'?tipoCert={t}')


class TestSelectorDeMetrica:
    def test_hay_dos_botones_entregas_y_devoluciones(self, auth_client, dos_tipos):
        html = _pagina(auth_client)
        assert 'data-metrica="entregas"' in html and 'data-metrica="devoluciones"' in html
        assert re.search(r'data-metrica="entregas"[^>]*aria-pressed="true"', html)
        assert re.search(r'data-metrica="devoluciones"[^>]*aria-pressed="false"', html)


class TestDisponiblesPorTipo:
    def test_seccion_desglosa_por_tipo_y_suma_el_total(self, auth_client, escenario, tipo):
        from app.models.tipo_certificado import TipoCertificado
        otro = TipoCertificado(name='Nacimientos', color='#198754', activo=True)
        db.session.add(otro)
        db.session.flush()
        make_folio(otro, anio=HOY, numero=500, estado='disponible', rangoId=3)
        make_folio(otro, anio=HOY, numero=501, estado='disponible', rangoId=3)
        make_folio(otro, anio=HOY, numero=502, estado='disponible', rangoId=3, nulo=True)
        db.session.commit()
        total, por_tipo = _disponibles(_pagina(auth_client))
        assert por_tipo == {tipo.id: 1, otro.id: 2}   # el nulo no cuenta
        assert total == sum(por_tipo.values())

    def test_filtro_de_tipo_deja_solo_ese(self, auth_client, escenario, tipo):
        _, por_tipo = _disponibles(_pagina(auth_client, f'?tipoCert={tipo.id}'))
        assert por_tipo == {tipo.id: 1}

    def test_no_queda_tarjeta_kpi_de_disponibles(self, auth_client, escenario):
        assert 'data-kpi="disponible"' not in _pagina(auth_client)

    def test_siguiente_folio_es_el_mas_bajo_no_nulo(self, auth_client, escenario, tipo):
        make_folio(tipo, anio=HOY, numero=50, estado='disponible', rangoId=4, nulo=True)
        make_folio(tipo, anio=HOY, numero=90, estado='disponible', rangoId=4)
        make_folio(tipo, anio=HOY, numero=95, estado='entregado', rangoId=4)
        db.session.commit()
        html = _pagina(auth_client)
        assert re.search(r'Siguiente folio</div>\s*<div[^>]*>90</div>', html)

    def test_todos_los_anios_toma_el_mas_antiguo_y_muestra_el_anio(self, auth_client, escenario, tipo):
        make_folio(tipo, anio=ANTES, numero=700, estado='disponible', rangoId=5)
        db.session.commit()
        html = _pagina(auth_client, '?anioCert=')
        assert re.search(r'Siguiente folio \(%d\)</div>\s*<div[^>]*>700</div>' % ANTES, html)

    def test_tipo_sin_disponibles(self, auth_client, escenario, tipo):
        assert 'Sin folios disponibles' in _pagina(auth_client, f"?centroId={escenario['a'].id}")
