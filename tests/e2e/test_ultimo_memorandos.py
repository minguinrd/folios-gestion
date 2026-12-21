"""Memorándums en el navegador: hacer uno desde la app, ver su PDF y entregarlo.

Corre al final (orden alfabético): reserva y entrega folios de 2027 de
Defunciones (sembrados en servidor.py, 5000–5059) a CPN Norte.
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
    for intento in range(2):
        page.goto(f'{base_url}/auth/login')
        if page.locator('input[name=username]').count():
            page.fill('input[name=username]', 'operador')
            page.fill('input[name=password]', CLAVE)
            page.click('[type=submit]')
        try:
            page.wait_for_url(re.compile(r'/dashboard/'), timeout=5000)
            break
        except Exception:
            # El login admite 10 peticiones/min (GET y POST cuentan) y los
            # módulos anteriores ya las gastaron: se espera al minuto siguiente.
            if intento:
                raise
            vigia.problemas[:] = [x for x in vigia.problemas if '429' not in x]  # esperado
            page.wait_for_timeout(61_000)
    page.wait_for_load_state('networkidle')
    yield page
    ctx.close()


@pytest.fixture(autouse=True)
def _captura_si_falla(request, pagina):
    request.node._pagina_e2e = pagina


def test_hacer_memo_pdf_y_entregarlo(pagina, base_url):
    anio = max(__import__('datetime').date.today().year, 2027)  # la numeración empieza en 2027
    pagina.goto(f'{base_url}/entregas/')
    pagina.click('#sidebar-wrapper a:has-text("Memorándums")')  # ítem propio del menú
    pagina.click('text=Nuevo memorándum')
    expect(pagina.get_by_text(f'DPSS1-{anio}-0001')).to_be_visible()

    pagina.select_option('#centroId', label='CPN Norte')
    fila = pagina.locator('tbody[data-fila]').first
    fila.locator('[data-campo=tipo]').select_option(label='Defunciones')
    fila.locator('[data-campo=anio]').select_option('2027')
    fila.locator('[data-campo=cantidad]').fill('25')
    expect(fila.locator('[data-campo=hasta]')).to_have_value('5024')
    expect(pagina.get_by_text('25 de 25 disponibles')).to_be_visible()

    pagina.click('[data-factura-registrar]')
    pagina.click('.swal2-confirm')
    pagina.wait_for_url(re.compile(r'/entregas/memos/\d+$'))
    expect(pagina.locator('.app-toast').last).to_contain_text(
        f'Memorándum DPSS1-{anio}-0001 creado: 25 folios reservados para CPN Norte')

    pdf = pagina.request.get(base_url + pagina.get_attribute('a:has-text("Memorándum PDF")', 'href'))
    assert pdf.status == 200 and pdf.body().startswith(b'%PDF')

    pagina.fill('#recibidoPor', 'Ana Pérez')
    pagina.click('#entregar-memo [type=submit]')
    pagina.click('.swal2-confirm')
    expect(pagina.locator('.app-toast').last).to_contain_text('1 entrega registrada con 25 folios')
    pagina.wait_for_url(re.compile(r'/entregas/\d+$'))   # detalle de la entrega, con su conduce
    expect(pagina.locator('#conduce-pdf')).to_be_visible()
    pagina.goto(pagina.url.rsplit('/', 1)[0] + '/memos')
    pagina.click('a:has-text("DPSS1-")')
    expect(pagina.locator('#entregar-memo')).to_have_count(0)
