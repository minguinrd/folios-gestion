"""Subida de escaneos por tandas con barra de avance (static/js/escaneos_subida.js).

Corre después de test_recorrido (orden alfabético): marca folios como
escaneados, así que no debe ir antes de pruebas que cuenten estados.
"""
import re

import pytest
from playwright.sync_api import expect

from tests.e2e.servidor import CLAVE

pytestmark = pytest.mark.e2e

JPG = b'\xff\xd8\xff\xe0' + b'0' * 300


@pytest.fixture(scope='module')
def pagina(navegador, vigia, base_url):
    ctx = navegador.new_context(viewport={'width': 1366, 'height': 900}, locale='es-DO')
    page = ctx.new_page()
    vigia.vigilar(page)
    page.goto(f'{base_url}/auth/login')
    page.fill('input[name=username]', 'admin')
    page.fill('input[name=password]', CLAVE)
    page.click('[type=submit]')
    page.wait_for_url(re.compile(r'/dashboard/'))
    page.wait_for_load_state('networkidle')  # los sondeos del dashboard no se abortan al navegar
    yield page
    ctx.close()


@pytest.fixture(autouse=True)
def _captura_si_falla(request, pagina):
    request.node._pagina_e2e = pagina


def _archivos(n, inicio=1):
    return [{'name': f'{i}.jpg', 'mimeType': 'image/jpeg', 'buffer': JPG}
            for i in range(inicio, inicio + n)]


def _preparar(pagina, base_url, archivos):
    pagina.goto(f'{base_url}/escaneos/subir')
    pagina.wait_for_load_state('networkidle')
    pagina.select_option('#tipo', label='Defunciones')
    pagina.set_input_files('#archivos', archivos)


def test_2000_archivos_por_tandas_con_barra_de_avance(pagina, base_url):
    # 1000–1199 existen como folios; el resto queda "sin coincidencia" pero se guarda.
    _preparar(pagina, base_url, _archivos(2000, inicio=1))
    # Se observa la barra mientras sube: debe pasar por valores intermedios.
    pagina.evaluate("""() => {
        window.__pct = [];
        const b = document.getElementById('progreso-barra');
        new MutationObserver(() => window.__pct.push(+b.getAttribute('aria-valuenow')))
            .observe(b, {attributes: true, attributeFilter: ['aria-valuenow']});
    }""")
    pagina.click('#form-escaneos [type=submit]')
    expect(pagina.locator('#progreso-escaneos')).to_be_visible()
    expect(pagina.locator('#resultado-js')).to_be_visible(timeout=120_000)

    resumen = pagina.locator('#resultado-js-resumen').inner_text()
    assert '200 archivo(s) con folio marcado' in resumen, resumen
    assert '1.800 sin coincidencia' in resumen or '1,800 sin coincidencia' in resumen, resumen
    assert pagina.locator('#resultado-js-filas tr').count() == 2000
    assert 'Completado' in pagina.locator('#progreso-texto').inner_text()
    pcts = pagina.evaluate('window.__pct')
    assert pcts[-1] == 100 and any(0 < p < 100 for p in pcts), pcts
    assert pagina.locator('#form-escaneos [type=submit]').is_enabled()
    assert pagina.input_value('#archivos') == ''  # no se re-sube por accidente


def test_mas_de_2000_archivos_se_rechazan_sin_enviar(pagina, base_url):
    _preparar(pagina, base_url, _archivos(2001))
    pagina.click('#form-escaneos [type=submit]')
    expect(pagina.locator('#archivos-error')).to_contain_text('máximo es')
    expect(pagina.locator('#progreso-escaneos')).to_be_hidden()
    expect(pagina.locator('#resultado-js')).to_be_hidden()


def test_cancelar_detiene_y_marca_no_enviados(pagina, base_url, vigia):
    _preparar(pagina, base_url, _archivos(600, inicio=3000))
    pagina.click('#form-escaneos [type=submit]')
    expect(pagina.locator('#progreso-escaneos')).to_be_visible()
    pagina.click('#progreso-cancelar')
    expect(pagina.locator('#resultado-js')).to_be_visible(timeout=60_000)
    assert 'cancelada' in pagina.locator('#resultado-js-resumen').inner_text().lower()
    assert pagina.locator('#resultado-js-filas tr .badge:has-text("No enviado")').count() > 0
    assert pagina.locator('#form-escaneos [type=submit]').is_enabled()
    # abort() de la petición en vuelo es lo buscado, no un problema de red
    pagina.wait_for_timeout(200)
    for p in [p for p in vigia.problemas if '/escaneos/subir' in p and 'ERR_ABORTED' in p]:
        vigia.problemas.remove(p)


def test_reescanear_carpetas_pide_confirmacion_y_vuelve_a_escaneos(pagina, base_url):
    pagina.goto(f'{base_url}/escaneos/subir')
    pagina.wait_for_load_state('networkidle')
    pagina.click('#btn-reescanear')
    expect(pagina.locator('.swal2-popup')).to_be_visible()
    pagina.wait_for_timeout(300)
    pagina.click('.swal2-confirm')
    pagina.wait_for_url(re.compile(r'/escaneos/subir$'))
    pagina.wait_for_load_state('networkidle')
    assert 'Validación completada' in pagina.content()
