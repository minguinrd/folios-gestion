"""Captura rápida de datos de defunción en Chromium: teclado, bloqueo de nulos.

Usa los datos de tests/e2e/servidor.py: Defunciones con captura activada,
folio 1040 nulo, 1100 disponible.
"""
import re

import pytest
from playwright.sync_api import expect

from tests.e2e.servidor import CLAVE

pytestmark = pytest.mark.e2e


@pytest.fixture(scope='module')
def pagina(navegador, vigia, base_url):
    ctx = navegador.new_context(viewport={'width': 1366, 'height': 900}, locale='es-DO')
    page = ctx.new_page()
    vigia.vigilar(page)
    page.goto(f'{base_url}/auth/login')
    page.fill('input[name=username]', 'operador')
    page.fill('input[name=password]', CLAVE)
    page.click('[type=submit]')
    page.wait_for_url(re.compile(r'/dashboard/'))
    page.wait_for_load_state('networkidle')
    yield page
    ctx.close()


@pytest.fixture(autouse=True)
def _captura_si_falla(request, pagina):
    request.node._pagina_e2e = pagina


def test_captura_por_teclado(pagina, base_url):
    pagina.goto(f'{base_url}/defunciones/capturar')
    expect(pagina.locator('#captura-folio')).to_be_focused()
    pagina.keyboard.type('1100')
    pagina.keyboard.press('Enter')
    expect(pagina.locator('#captura-panel')).to_contain_text('Defunciones')
    expect(pagina.locator('#captura-edad')).to_be_focused()
    pagina.keyboard.type('27')
    pagina.keyboard.press('Enter')
    expect(pagina.locator('#captura-p14')).to_be_focused()
    pagina.keyboard.press('1')
    expect(pagina.locator('#captura-p14')).to_have_value('1')
    pagina.keyboard.press('Enter')
    expect(pagina.locator('#captura-p22')).to_be_focused()
    pagina.keyboard.press('8')
    expect(pagina.locator('#captura-p22')).to_have_value('8')
    pagina.keyboard.press('Enter')
    expect(pagina.locator('#captura-recientes')).to_contain_text('1100')
    expect(pagina.locator('#captura-folio')).to_be_focused()
    expect(pagina.locator('#captura-folio')).to_have_value('')

    pagina.wait_for_load_state('networkidle')
    pagina.goto(f'{base_url}/defunciones/?busqueda=1100')
    fila = pagina.locator('tr[data-folio="1100"]')
    expect(fila).to_contain_text('27')
    expect(fila).to_contain_text('Se ignora')
    expect(fila).to_contain_text('operador')


def test_lo_capturado_por_otro_no_aparece_ni_se_puede_tocar(pagina, base_url):
    """El 1150 lo capturó el admin: el operador (con permiso) no lo ve en su listado
    y la captura rápida lo bloquea sin mostrar la edad."""
    pagina.wait_for_load_state('networkidle')
    pagina.goto(f'{base_url}/defunciones/?busqueda=1150')
    expect(pagina.locator('tr[data-folio="1150"]')).to_have_count(0)
    pagina.wait_for_load_state('networkidle')
    pagina.goto(f'{base_url}/defunciones/capturar')
    pagina.fill('#captura-folio', '1150')
    pagina.press('#captura-folio', 'Enter')
    expect(pagina.locator('#captura-bloqueo')).to_contain_text('otro usuario')
    expect(pagina.locator('#captura-guardar')).to_be_disabled()
    pagina.wait_for_load_state('networkidle')


def test_folio_nulo_bloqueado(pagina, base_url):
    pagina.wait_for_load_state('networkidle')
    pagina.goto(f'{base_url}/defunciones/capturar')
    pagina.fill('#captura-folio', '1040')
    pagina.press('#captura-folio', 'Enter')
    expect(pagina.locator('#captura-bloqueo')).to_contain_text('Folio nulo')
    expect(pagina.locator('#captura-edad')).to_be_disabled()
    expect(pagina.locator('#captura-guardar')).to_be_disabled()
    pagina.wait_for_load_state('networkidle')


def test_cambiar_folio_sin_enter_invalida_el_cargado(pagina, base_url):
    """Escribir otro número (o cambiar año/tipo) suelta el folio cargado:
    nunca se guarda en el folio anterior."""
    pagina.wait_for_load_state('networkidle')
    pagina.goto(f'{base_url}/defunciones/capturar')
    pagina.fill('#captura-folio', '1101')
    pagina.press('#captura-folio', 'Enter')
    expect(pagina.locator('#captura-edad')).to_be_enabled()
    pagina.fill('#captura-folio', '1102')
    expect(pagina.locator('#captura-edad')).to_be_disabled()
    expect(pagina.locator('#captura-panel')).to_be_hidden()

    pagina.press('#captura-folio', 'Enter')
    expect(pagina.locator('#captura-edad')).to_be_enabled()
    # El seed tiene un solo año: se dispara el change como lo haría el select.
    pagina.dispatch_event('#captura-anio', 'change')
    expect(pagina.locator('#captura-edad')).to_be_disabled()
    pagina.wait_for_load_state('networkidle')


def test_edad_fuera_de_10_a_49_no_avanza_ni_guarda(pagina, base_url):
    pagina.wait_for_load_state('networkidle')
    pagina.goto(f'{base_url}/defunciones/capturar')
    pagina.fill('#captura-folio', '1101')
    pagina.press('#captura-folio', 'Enter')
    expect(pagina.locator('#captura-edad')).to_be_enabled()
    for edad in ('9', '50'):
        pagina.fill('#captura-edad', edad)
        pagina.press('#captura-edad', 'Enter')
        expect(pagina.locator('#captura-edad')).to_be_focused()
        expect(pagina.locator('#flash-toasts')).to_contain_text('entre 10 y 49')
    pagina.wait_for_load_state('networkidle')


def test_en_movil_se_busca_sin_tecla_enter(pagina, base_url):
    """iOS no trae Enter en el teclado numérico y la tecla «Ir» de Android envía
    el formulario: el botón Buscar y el envío sin folio cargado buscan."""
    pagina.set_viewport_size({'width': 390, 'height': 844})
    try:
        pagina.goto(f'{base_url}/defunciones/capturar')
        pagina.fill('#captura-folio', '1100')
        pagina.click('#captura-buscar')
        expect(pagina.locator('#captura-panel')).to_contain_text('Defunciones')
        expect(pagina.locator('#captura-edad')).to_be_focused()

        pagina.fill('#captura-folio', '')  # suelta el folio cargado
        pagina.fill('#captura-folio', '1100')
        expect(pagina.locator('#captura-edad')).to_be_disabled()
        pagina.evaluate("document.getElementById('form-captura').requestSubmit()")
        expect(pagina.locator('#captura-edad')).to_be_focused()
    finally:
        pagina.set_viewport_size({'width': 1366, 'height': 900})
