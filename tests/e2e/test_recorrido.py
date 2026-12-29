"""Recorrido de la interfaz en Chromium: lo que los tests con test_client no ven.

Fuentes e íconos locales, Chart.js, modales de Bootstrap, SweetAlert2, DataTables,
flatpickr, selección por rango, CSP sin violaciones y sin peticiones a otros orígenes.

Las pruebas van en orden y comparten página y datos (ver tests/e2e/servidor.py):
el objetivo manual de una alimenta el sugerido de la siguiente, la entrega
de una es la devolución de la otra. Correr el módulo completo.
"""
import re

import pytest
from playwright.sync_api import expect

from tests.e2e.servidor import CLAVE

pytestmark = pytest.mark.e2e


def login(page, base_url, usuario):
    page.goto(f'{base_url}/auth/login')
    page.fill('input[name=username]', usuario)
    page.fill('input[name=password]', CLAVE)
    page.click('[type=submit]')
    page.wait_for_url(re.compile(r'/dashboard/'))


@pytest.fixture(scope='module')
def pagina(navegador, vigia):
    ctx = navegador.new_context(viewport={'width': 1366, 'height': 900}, locale='es-DO')
    page = ctx.new_page()
    vigia.vigilar(page)
    yield page
    ctx.close()


@pytest.fixture(autouse=True)
def _captura_si_falla(request, pagina):
    request.node._pagina_e2e = pagina


def test_login_fuentes_e_iconos_locales(pagina, base_url):
    pagina.goto(f'{base_url}/auth/login')
    pagina.wait_for_load_state('networkidle')
    assert pagina.evaluate("document.fonts.check('16px \"Fira Sans\"')")
    fa = pagina.evaluate("getComputedStyle(document.querySelector('.fas, .fa-solid'), '::before').fontFamily")
    assert 'Font Awesome' in fa
    assert 'Dirección Provincial de Salud Santiago 1' in pagina.content()


def test_dashboard_grafico_y_modal_kpi(pagina, base_url):
    login(pagina, base_url, 'admin')
    pagina.wait_for_load_state('networkidle')
    assert pagina.evaluate("!!(window.Chart && Chart.getChart(document.getElementById('tendenciaChart')))")

    # Una serie por tipo de certificado y el total al final; el botón cambia la métrica.
    datasets = "Chart.getChart(document.getElementById('tendenciaChart')).data.datasets"
    entregas = pagina.evaluate(f"{datasets}.map(d => [d.label, d.data.reduce((a, b) => a + b, 0)])")
    assert entregas[-1][0] == 'Total' and len(entregas) >= 2, entregas
    assert entregas[-1][1] == sum(n for _, n in entregas[:-1]), 'el total no suma los tipos'
    pagina.click('#tendencia-metrica [data-metrica="devoluciones"]')
    assert pagina.get_attribute('#tendencia-metrica [data-metrica="devoluciones"]', 'aria-pressed') == 'true'
    assert pagina.get_attribute('#tendencia-metrica [data-metrica="entregas"]', 'aria-pressed') == 'false'
    devoluciones = pagina.evaluate(f"{datasets}.map(d => [d.label, d.data.reduce((a, b) => a + b, 0)])")
    assert devoluciones != entregas, 'el gráfico no cambió de métrica'
    assert devoluciones[-1][0] == 'Total'
    pagina.click('#tendencia-metrica [data-metrica="entregas"]')

    # Cambiar de tema sin recargar repinta el gráfico (antes quedaba con los colores viejos).
    rejilla = "Chart.getChart(document.getElementById('tendenciaChart')).options.scales.y.grid.color"
    clara = pagina.evaluate(rejilla)
    pagina.click('#theme-toggle')
    pagina.wait_for_function(f"{rejilla} !== '{clara}'")
    pagina.click('#theme-toggle')
    pagina.wait_for_function(f"{rejilla} === '{clara}'")

    pagina.click('.kpi-card[data-kpi="entregado"]')
    expect(pagina.locator('#kpiModal')).to_be_visible()
    pagina.wait_for_timeout(500)  # Bootstrap ignora Escape durante la animación de apertura
    pagina.keyboard.press('Escape')
    expect(pagina.locator('#kpiModal')).to_be_hidden()

    pagina.focus('.kpi-card[data-kpi="nulo"]')
    pagina.keyboard.press('Enter')
    expect(pagina.locator('#kpiModal')).to_be_visible()
    assert 'Folios nulos por tipo' in pagina.locator('#kpiModal').inner_text()
    pagina.wait_for_timeout(500)
    pagina.keyboard.press('Escape')
    expect(pagina.locator('#kpiModal')).to_be_hidden()

    secciones = [s.strip().lower() for s in pagina.locator('.sidebar-section').all_inner_texts()]
    assert secciones == ['operación', 'control', 'administración']


def test_menu_lateral_cabe_en_la_ventana(pagina, base_url):
    # Acordeón: al cargar solo abre la sección del ítem activo, así el menú del
    # admin cabe sin desplazar; si el usuario abre todas, el menú se desplaza.
    pagina.goto(f'{base_url}/dashboard/')
    abiertas = pagina.locator('.sidebar-grupo[open] > summary').all_inner_texts()
    assert [t.strip().lower() for t in abiertas] == ['operación']
    alto = pagina.evaluate("document.getElementById('sidebar-wrapper').scrollHeight")
    assert 0 < alto <= 900, f'el menú mide {alto}px en una ventana de 900px'


def test_menu_acordeon_abre_la_seccion_activa(pagina, base_url):
    pagina.goto(f'{base_url}/auditoria/')
    grupo = pagina.locator('.sidebar-grupo:has(a.active)')
    assert grupo.locator('summary').inner_text().strip().lower() == 'control'
    assert grupo.get_attribute('open') is not None
    operacion = pagina.locator('.sidebar-grupo').first
    assert operacion.get_attribute('open') is None
    operacion.locator('summary').click()
    expect(operacion.locator('a:has-text("Dashboard")')).to_be_visible()
    pagina.goto(f'{base_url}/entregas/memos')
    activo = pagina.locator('#sidebar-wrapper a.active')
    assert activo.inner_text().strip() == 'Memorándums'


def test_ocultar_y_mostrar_menu_no_desborda(pagina, base_url):
    # Al ocultar el menú el gráfico se ensancha; al mostrarlo, el contenedor (ítem
    # flex sin min-width: 0) no encogía y la página quedaba 260 px fuera de pantalla.
    pagina.goto(f'{base_url}/dashboard/')
    expect(pagina.locator('#tendenciaChart')).to_be_visible()
    for _ in range(2):
        pagina.click('#toggle-sidebar')
        pagina.wait_for_timeout(600)  # transición de 0.3 s + resize del gráfico
    ancho = pagina.evaluate('[document.documentElement.scrollWidth, innerWidth]')
    assert ancho[0] <= ancho[1], f'la página mide {ancho[0]}px en una ventana de {ancho[1]}px'



def test_folios_menu_validar_sweetalert_y_modal(pagina, base_url):
    pagina.goto(f'{base_url}/folios/')
    assert 'Mostrando 1–25 de 400' in pagina.content()

    pagina.click('#menu-validar')
    expect(pagina.locator('.dropdown-menu.show')).to_be_visible()
    pagina.click('#btn-validar-escaneados')
    expect(pagina.locator('.swal2-popup')).to_be_visible()
    pagina.wait_for_timeout(300)
    pagina.click('.swal2-cancel')
    expect(pagina.locator('.swal2-popup')).to_be_hidden()

    # Digitado/Nulo solo en folios devueltos.
    pagina.goto(f'{base_url}/folios/?estado=disponible')
    expect(pagina.locator('[data-marcar-folio]')).to_have_count(0)
    pagina.goto(f'{base_url}/folios/?estado=devuelto')
    boton = pagina.locator('[data-marcar-folio=digitado]').first
    expect(boton).to_have_attribute('aria-pressed', 'false')
    boton.click()
    expect(pagina.locator('.swal2-popup')).to_contain_text('digitado')
    pagina.click('.swal2-confirm')
    expect(pagina.locator('[data-marcar-folio=digitado]').first).to_have_attribute('aria-pressed', 'true')

    # Marcar nulo pide un comentario opcional que queda en el detalle del folio.
    # El folio sale del filtro Devuelto (los nulos se listan con el filtro Nulo).
    pagina.locator('[data-marcar-folio=nulo][data-folio="1000"]').click()
    pagina.fill('.swal2-textarea', 'Llegó roto, ilegible')
    pagina.click('.swal2-confirm')
    expect(pagina.locator('[data-folio="1000"]')).to_have_count(0)
    pagina.goto(f'{base_url}/folios/?estado=nulo')
    nulo = pagina.locator('[data-marcar-folio=nulo][data-folio="1000"]')
    expect(nulo).to_have_attribute('aria-pressed', 'true')
    detalle = pagina.locator('a.fw-bold', has_text='1000').first.get_attribute('href')
    # Desmarcar no pide comentario (y deja el folio como estaba para las pruebas siguientes).
    nulo.click()
    expect(pagina.locator('.swal2-popup')).to_be_visible()
    expect(pagina.locator('.swal2-textarea')).to_be_hidden()
    pagina.click('.swal2-confirm')
    expect(nulo).to_have_count(0)
    pagina.goto(base_url + detalle)
    expect(pagina.locator('#comentarios')).to_contain_text('Llegó roto, ilegible')

    pagina.goto(f'{base_url}/folios/?digitado=si')
    assert 'Mostrando 1–1 de 1' in pagina.content()
    assert pagina.locator('#limpiar-filtros').is_visible()

    # «Marcar digitados»: filtros + casillas de devueltos sin digitar, con confirmación.
    pagina.click('[data-marcar-digitados]')
    popup = pagina.locator('.swal2-popup')
    popup.locator('#md-centro').select_option(label='Hospital Central')
    popup.locator('#md-tipo').select_option(label='Defunciones')
    casillas = popup.locator('#md-lista input')
    expect(casillas).to_have_count(17)  # 1001–1017 (el 1000 ya está digitado)
    pagina.click('.swal2-confirm')
    expect(popup).to_contain_text('Seleccione al menos un folio.')
    popup.locator('#md-lista input[data-folio="1001"]').check()
    popup.locator('#md-lista input[data-folio="1002"]').check()
    expect(popup.locator('#md-contador')).to_have_text('2 de 17 seleccionados')
    pagina.click('.swal2-confirm')
    expect(popup).to_contain_text('¿Marcar 2 folios como digitados?')
    with pagina.expect_response('**/folios/marcar-digitados') as respuesta:
        pagina.click('.swal2-confirm')
    assert respuesta.value.json()['message'] == '2 folios marcados como digitados.'
    pagina.goto(f'{base_url}/folios/?digitado=si')
    assert 'Mostrando 1–3 de 3' in pagina.content()
    pagina.goto(f'{base_url}/folios/?estado=entregado')
    assert pagina.locator('.badge.bg-info:has-text("Entregado")').count() > 0


def test_avisos_no_tapan_el_encabezado(pagina, base_url):
    pagina.goto(f'{base_url}/folios/')
    pagina.evaluate("AppToast.mostrar('Aviso de prueba', 'info')")
    aviso = pagina.locator('.app-toast').last
    expect(aviso).to_be_visible()
    pagina.wait_for_timeout(350)  # animación de entrada
    a = aviso.bounding_box()
    e = pagina.locator('#contenido > .d-flex.justify-content-between').first.bounding_box()
    solapa = not (a['x'] + a['width'] <= e['x'] or e['x'] + e['width'] <= a['x']
                  or a['y'] + a['height'] <= e['y'] or e['y'] + e['height'] <= a['y'])
    assert not solapa, f'el aviso (y={a["y"]:.0f}) tapa el encabezado (y={e["y"]:.0f})'


def test_centro_migas_datatables_y_objetivo_manual(pagina, base_url):
    pagina.goto(f'{base_url}/centros/')
    pagina.click('text=Hospital Central')
    pagina.wait_for_url(re.compile(r'/detail'))
    pagina.wait_for_load_state('networkidle')
    assert pagina.locator('nav[aria-label="Ruta de navegación"]').inner_text().count('Centros') == 1
    assert pagina.locator('.dataTables_wrapper').count() > 0

    pagina.click('text=Ajustar objetivos')
    pagina.fill('input[id^=objetivo_] >> nth=0', '40')  # Defunciones (orden alfabético)
    pagina.click('button:has-text("Guardar objetivos")')
    pagina.wait_for_url(re.compile(r'/detail'))
    fila = pagina.locator('#card-sugeridos tr:has-text("Defunciones")').inner_text()
    assert '28' in fila and 'Manual' in fila, fila  # objetivo 40 − 12 pendientes


def test_entrega_desde_sigue_al_cambiar_tipo(pagina, base_url):
    # «Desde» se repropone en cada cambio de tipo (antes solo el primero) y
    # «Hasta» se corre para conservar la cantidad.
    pagina.goto(f'{base_url}/entregas/create')
    fila = pagina.locator('#factura-items tbody[data-fila]').nth(0)
    fila.locator('[data-campo=tipo]').select_option(label='Defunciones')
    expect(fila.locator('[data-campo=desde]')).to_have_value('1030')
    fila.locator('[data-campo=hasta]').fill('1039')
    fila.locator('[data-campo=tipo]').select_option(label='Nacimientos Nacionales')
    expect(fila.locator('[data-campo=desde]')).to_have_value('1000')
    expect(fila.locator('[data-campo=hasta]')).to_have_value('1009')
    expect(fila.locator('[data-campo=cantidad]')).to_have_value('10')


def test_entrega_cantidad_calcula_hasta(pagina, base_url):
    # «Hasta» = el N-ésimo disponible desde «Desde»: 1040 es nulo y se salta.
    pagina.goto(f'{base_url}/entregas/create')
    fila = pagina.locator('#factura-items tbody[data-fila]').nth(0)
    fila.locator('[data-campo=tipo]').select_option(label='Defunciones')
    expect(fila.locator('[data-campo=desde]')).to_have_value('1030')
    fila.locator('[data-campo=cantidad]').fill('28')
    expect(fila.locator('[data-campo=hasta]')).to_have_value('1058')
    expect(fila.locator('[data-campo=mensaje]')).to_have_text('28 de 29 disponibles; no: 1040')
    # Al salir del renglón se divide en tramos continuos (1040 es nulo).
    fila.locator('[data-campo=cantidad]').evaluate('e => e.blur()')
    fila2 = pagina.locator('#factura-items tbody[data-fila]').nth(1)
    expect(fila.locator('[data-campo=hasta]')).to_have_value('1039')
    expect(fila.locator('[data-campo=mensaje]')).to_contain_text('Se dividió en 2 renglones')
    expect(fila2.locator('[data-campo=desde]')).to_have_value('1041')
    expect(fila2.locator('[data-campo=hasta]')).to_have_value('1058')
    expect(pagina.locator('#factura-pie [data-total]')).to_have_text('28')
    # Cantidad va antes de Desde: cambiar Desde recalcula Hasta con la cantidad del renglón (10).
    fila.locator('[data-campo=desde]').fill('1100')
    expect(fila.locator('[data-campo=hasta]')).to_have_value('1109')
    # Un rango escrito a mano que cruza el nulo también se divide al salir del renglón.
    fila2.locator('[data-campo=desde]').fill('1035')
    fila2.locator('[data-campo=hasta]').fill('1045')
    fila2.locator('[data-campo=hasta]').evaluate('e => e.blur()')
    expect(pagina.locator('#factura-items tbody[data-fila]')).to_have_count(3)
    expect(fila2.locator('[data-campo=hasta]')).to_have_value('1039')
    fila3 = pagina.locator('#factura-items tbody[data-fila]').nth(2)
    expect(fila3.locator('[data-campo=desde]')).to_have_value('1041')
    expect(fila3.locator('[data-campo=hasta]')).to_have_value('1045')
    encabezados = [t.strip() for t in pagina.locator('#factura-items thead th').all_text_contents()]
    assert encabezados.index('Cantidad') < encabezados.index('Desde'), encabezados


def test_entrega_sugerido_rango_y_guardado(pagina, base_url):
    pagina.goto(f'{base_url}/entregas/create')
    pagina.select_option('#centroId', label='Hospital Central')
    expect(pagina.locator('#panel-sugeridos')).to_be_visible()
    assert 'Defunciones: sugerido 28' in pagina.locator('#lista-sugeridos').inner_text()

    # «Usar sugerido» toma 28 desde el siguiente disponible, un renglón por
    # tramo continuo: 1040 es nulo.
    pagina.click('#usar-sugerido')
    fila = pagina.locator('#factura-items tbody[data-fila]').nth(0)
    expect(fila.locator('[data-campo=desde]')).to_have_value('1030')
    expect(fila.locator('[data-campo=hasta]')).to_have_value('1039')
    expect(fila.locator('[data-campo=cantidad]')).to_have_value('10')
    partida = pagina.locator('#factura-items tbody[data-fila]').nth(1)
    expect(partida.locator('[data-campo=desde]')).to_have_value('1041')
    expect(partida.locator('[data-campo=hasta]')).to_have_value('1058')
    expect(pagina.locator('#factura-pie [data-total]')).to_have_text('28')
    partida.locator('[data-quitar-fila]').click()

    fila.locator('[data-campo=desde]').fill('1100')
    fila.locator('[data-campo=hasta]').fill('1109')
    expect(fila.locator('[data-campo=mensaje]')).to_have_text('10 de 10 disponibles')

    # Un folio no se cuenta dos veces: el segundo renglón avisa el cruce.
    pagina.click('#factura-agregar')
    fila2 = pagina.locator('#factura-items tbody[data-fila]').nth(1)
    fila2.locator('[data-campo=desde]').fill('1105')
    fila2.locator('[data-campo=hasta]').fill('1112')
    expect(fila2.locator('[data-campo=mensaje]')).to_contain_text('ya en el renglón 1')
    expect(pagina.locator('#factura-pie [data-total]')).to_have_text('13')
    fila2.locator('[data-quitar-fila]').click()
    expect(pagina.locator('#factura-pie [data-total]')).to_have_text('10')

    # flatpickr deja el input en solo lectura: la fecha se fija con su API
    pagina.evaluate("document.querySelector('#fechaEntrega')._flatpickr.setDate('20/11/2026', true, 'd/m/Y')")
    pagina.fill('#recibidoPor', 'Ana Pérez')
    pagina.click('[data-factura-registrar]')
    dialogo = pagina.locator('.swal2-popup')
    expect(dialogo).to_contain_text('Centro de salud: Hospital Central')
    expect(dialogo).to_contain_text('10 folios afectados')
    expect(dialogo.locator('li')).to_have_text(['Defunciones 2026: 1100–1109 (10 folios)'])
    pagina.click('.swal2-confirm')
    # Tras registrar, al detalle de la entrega: allí está su conduce.
    pagina.wait_for_url(re.compile(r'/entregas/\d+$'))
    assert '1 entrega registrada con 10 folios' in pagina.content()
    assert 'Ana Pérez' in pagina.content()
    conduce = pagina.request.get(base_url + pagina.get_attribute('#conduce-pdf', 'href'))
    assert conduce.status == 200 and conduce.body().startswith(b'%PDF')
    pagina.goto(f'{base_url}/entregas/')
    assert 'Mostrando 1–' in pagina.content()


def test_devolucion_seleccion_sobre_pendientes(pagina, base_url):
    pagina.goto(f'{base_url}/devoluciones/create')
    fila = pagina.locator('#factura-items tbody[data-fila]').nth(0)
    expect(fila.locator('[data-campo=tipo]')).to_be_disabled()  # primero el centro
    pagina.select_option('#centro-select', label='Hospital Central')
    # Pendientes del centro agrupados en rangos consecutivos (1100–1109: la entrega anterior).
    filas_pend = pagina.locator('#pendientes-centro tbody tr')
    expect(filas_pend).to_have_count(2)
    expect(filas_pend.nth(0)).to_have_text(re.compile(r'Defunciones\s*2026\s*1018\s*1029\s*12'))
    expect(filas_pend.nth(1)).to_have_text(re.compile(r'Defunciones\s*2026\s*1100\s*1109\s*10'))
    expect(pagina.locator('#pendientes-centro tfoot')).to_contain_text('22')
    fila.locator('[data-campo=tipo]').select_option(label='Defunciones')
    fila.locator('[data-campo=desde]').fill('1018')
    fila.locator('[data-campo=hasta]').fill('1022')
    expect(fila.locator('[data-campo=mensaje]')).to_have_text('5 de 5 pendientes')
    pagina.click('[data-factura-registrar]')
    expect(pagina.locator('.swal2-popup')).to_contain_text('Centro de salud: Hospital Central')
    expect(pagina.locator('.swal2-popup')).to_contain_text('5 folios afectados')
    expect(pagina.locator('.swal2-popup li')).to_have_text(['Defunciones 2026: 1018–1022 (5 folios)'])
    pagina.click('.swal2-cancel')  # cancelar no envía ni deja el botón trabado
    assert '/devoluciones/create' in pagina.url
    expect(pagina.locator('[data-factura-registrar]')).to_be_enabled()

    # Otro centro: los mismos renglones se revalidan contra sus pendientes.
    pagina.select_option('#centro-select', label='CPN Norte')
    expect(pagina.locator('#pendientes-centro')).to_contain_text('no tiene folios pendientes')
    expect(fila.locator('[data-campo=mensaje]')).to_contain_text('Ninguno pendiente')
    expect(pagina.locator('[data-factura-registrar]')).to_be_disabled()


def _fila(pagina, n):
    return pagina.locator('#factura-items tbody[data-fila]').nth(n)


def test_recepcion_confirma_rango(pagina, base_url):
    pagina.goto(f'{base_url}/recepcion/create')
    fila = _fila(pagina, 0)
    fila.locator('[data-campo=tipo]').select_option(label='Defunciones')
    fila.locator('[data-campo=anio]').fill('2026')  # input digitable (folios del próximo año)
    fila.locator('[data-campo=desde]').fill('9001')
    fila.locator('[data-campo=hasta]').fill('9050')
    expect(fila.locator('[data-campo=cantidad]')).to_have_text('50')

    pagina.click('#factura-agregar')
    fila2 = _fila(pagina, 1)
    fila2.locator('[data-campo=tipo]').select_option(label='Nacimientos Nacionales')
    fila2.locator('[data-campo=desde]').fill('1')
    fila2.locator('[data-campo=hasta]').fill('10')
    expect(pagina.locator('#factura-pie [data-total]')).to_have_text('60')
    expect(pagina.locator('#factura-pie')).to_contain_text('Nacimientos Nacionales')

    pagina.click('[data-factura-registrar]')
    dialogo = pagina.locator('.swal2-popup')
    expect(dialogo).to_contain_text('2 rangos')
    expect(dialogo).to_contain_text('Defunciones 2026: 9001–9050 (50)')
    pagina.click('.swal2-cancel')
    assert '/recepcion/create' in pagina.url


def test_recepcion_avisa_solape_en_vivo(pagina, base_url):
    pagina.goto(f'{base_url}/recepcion/create')
    fila = _fila(pagina, 0)
    fila.locator('[data-campo=tipo]').select_option(label='Defunciones')
    fila.locator('[data-campo=desde]').fill('1000')
    fila.locator('[data-campo=hasta]').fill('1010')
    expect(fila.locator('[data-campo=mensaje]')).to_contain_text('Se cruza con el rango 1000–1199')
    expect(pagina.locator('[data-factura-registrar]')).to_be_disabled()
    fila.locator('[data-campo=desde]').fill('5000')
    fila.locator('[data-campo=hasta]').fill('5004')
    expect(pagina.locator('[data-factura-registrar]')).to_be_enabled()
    # Ceros a la izquierda (como en el talonario) valen igual.
    fila.locator('[data-campo=desde]').fill('05000')
    expect(fila.locator('[data-campo=cantidad]')).to_have_text('5')


def test_marca_institucion_en_barra_superior(pagina, base_url):
    pagina.goto(f'{base_url}/marca/')
    pagina.fill('#institucion', 'Hospital Regional de Prueba')
    pagina.click('form[enctype] [type=submit]')
    pagina.wait_for_load_state('networkidle')
    expect(pagina.locator('nav.navbar')).to_contain_text('Hospital Regional de Prueba')


def test_temas_aplica_paleta_global(pagina, base_url):
    pagina.goto(f'{base_url}/temas/')
    pagina.click('label[for] >> text=Verde salud')
    pagina.click('button:has-text("Aplicar tema")')
    expect(pagina.locator('.alert-success, .app-toast')).to_contain_text('Verde salud')
    fondo = "getComputedStyle(document.getElementById('sidebar-wrapper')).backgroundColor"
    assert pagina.evaluate(fondo) == 'rgb(2, 44, 34)'  # #022C22
    # Lo que Bootstrap pinta con #0d6efd fijo también sigue la paleta (#047857)
    assert pagina.evaluate("getComputedStyle(document.querySelector('.breadcrumb a')).color") == 'rgb(4, 120, 87)'
    assert pagina.evaluate("getComputedStyle(document.querySelector('.form-check-input:checked')).backgroundColor") == 'rgb(4, 120, 87)'
    pagina.screenshot(path='.pytest_cache/e2e/temas_verde_salud.png', full_page=True)

    # Modo oscuro teñido del tema (temas._oscuros), no el pizarra fijo
    pagina.click('#theme-toggle')
    cuerpo = "getComputedStyle(document.body).backgroundColor"
    assert pagina.evaluate(cuerpo) == 'rgb(10, 24, 23)'  # dark_bg #0A1817
    assert pagina.evaluate(fondo) == 'rgb(3, 27, 22)'  # dark_sidebar #031B16
    pagina.click('#theme-toggle')

    pagina.click('label[for] >> text=Azul institucional')  # deja el tema por defecto
    pagina.click('button:has-text("Aplicar tema")')
    expect(pagina.locator('.alert-success, .app-toast')).to_contain_text('Azul institucional')
    assert pagina.evaluate(fondo) == 'rgb(30, 41, 59)'  # #1E293B


def test_tema_oscuro_y_pagina_de_error(pagina, base_url, vigia):
    pagina.goto(f'{base_url}/dashboard/')
    pagina.click('#theme-toggle')
    assert pagina.evaluate("document.documentElement.getAttribute('data-bs-theme')") == 'dark'
    pagina.click('#theme-toggle')
    assert pagina.evaluate("document.documentElement.getAttribute('data-bs-theme')") == 'light'

    pagina.goto(f'{base_url}/no-existe')
    radio = pagina.evaluate("getComputedStyle(document.querySelector('.btn-primary')).borderRadius")
    assert radio != '0px', 'la página de error quedó sin estilos'
    esperado = [p for p in vigia.problemas if 'status of 404' in p]  # el 404 buscado
    assert len(esperado) == 1
    vigia.problemas.remove(esperado[0])


def test_operador_movil_menu_reducido(navegador, base_url, vigia):
    ctx = navegador.new_context(viewport={'width': 390, 'height': 844})
    try:
        page = ctx.new_page()
        vigia.vigilar(page)
        login(page, base_url, 'operador')
        page.wait_for_load_state('networkidle')  # el sondeo de /api/en-linea del dashboard no se aborta al navegar
        page.goto(f'{base_url}/folios/')
        secciones = [s.strip().lower() for s in page.locator('.sidebar-section').all_inner_texts()]
        assert secciones == ['operación']
        assert page.locator('#sync-timer').count() == 0
        page.click('#toggle-sidebar')
        expect(page.locator('.sidebar-section').first).to_be_in_viewport()
    finally:
        ctx.close()


def test_csp_bloquea_script_inyectado(pagina, base_url, vigia):
    """Un <script> sin nonce (como el de una inyección) no se ejecuta."""
    pagina.goto(f'{base_url}/dashboard/')
    pagina.evaluate("""() => {
        const s = document.createElement('script');
        s.textContent = 'window.__inyectado = true';
        document.body.appendChild(s);
    }""")
    pagina.wait_for_timeout(100)
    assert pagina.evaluate('window.__inyectado === undefined')
    bloqueos = [p for p in vigia.problemas if 'Content Security Policy' in p]
    assert bloqueos, 'el navegador no reportó la violación de CSP'
    for p in bloqueos:  # la violación es lo esperado aquí, no un problema
        vigia.problemas.remove(p)


@pytest.mark.parametrize('ruta, titulo', [('entregas', 'Entrega #'), ('devoluciones', 'Devolución #')])
def test_clic_en_la_fila_abre_el_detalle(pagina, base_url, ruta, titulo):
    """Una fila por entrega/devolución; clic en cualquier celda → su detalle."""
    pagina.goto(f'{base_url}/{ruta}/?anioCert=')
    pagina.wait_for_load_state('networkidle')
    fila = pagina.locator(f'tr[data-href^="/{ruta}/"]').first
    destino = fila.get_attribute('data-href')
    fila.locator('td').nth(2).click()  # una celda cualquiera, no el enlace del #
    pagina.wait_for_url(re.compile(re.escape(destino) + '$'))
    expect(pagina.locator('h4')).to_contain_text(titulo)
    expect(pagina.get_by_role('heading', name='Rangos')).to_be_visible()
    pagina.wait_for_load_state('networkidle')


def test_editar_entrega_completa(pagina, base_url):
    """Editar la entrega 1100–1109: los rangos llegan precargados, un rango que
    se cruza con otra entrega no deja guardar (folios y centro), quitar folios advierte y la confirmación
    resume lo que cambia."""
    pagina.goto(f'{base_url}/entregas/?anioCert=&busqueda=1105')
    destino = pagina.locator('tr[data-href^="/entregas/"]').first.get_attribute('data-href')
    pagina.goto(f'{base_url}{destino}/edit')
    fila = _fila(pagina, 0)
    expect(fila.locator('[data-campo=desde]')).to_have_value('1100')
    expect(fila.locator('[data-campo=hasta]')).to_have_value('1109')
    expect(fila.locator('[data-campo=mensaje]')).to_have_text('10 de 10 disponibles')

    fila.locator('[data-campo=hasta]').fill('1107')
    expect(pagina.locator('#editor-aviso')).to_contain_text('Se quitarán 2 folios de la entrega (1108, 1109)')

    pagina.click('#factura-agregar')
    fila2 = _fila(pagina, 1)
    fila2.locator('[data-campo=desde]').fill('1027')
    fila2.locator('[data-campo=hasta]').fill('1031')
    expect(fila2.locator('[data-campo=mensaje]')).to_contain_text('3 folios se cruzan con otra entrega — #')
    expect(fila2.locator('[data-campo=mensaje]')).to_contain_text('(Hospital Central): 1027–1029')
    expect(pagina.locator('[data-factura-registrar]')).to_be_disabled()
    fila2.locator('[data-campo=desde]').fill('1110')
    fila2.locator('[data-campo=hasta]').fill('1111')
    expect(fila2.locator('[data-campo=mensaje]')).to_have_text('2 de 2 disponibles')

    pagina.click('[data-factura-registrar]')
    dialogo = pagina.locator('.swal2-popup')
    expect(dialogo).to_contain_text('se agregan 2 folios y se quitan 2 folios (vuelven a estar disponibles)')
    expect(dialogo.locator('li')).to_have_text(['Defunciones 2026: 1100–1107 (8)',
                                                'Defunciones 2026: 1110–1111 (2)'])
    pagina.click('.swal2-confirm')
    pagina.wait_for_url(re.compile(re.escape(destino) + '$'))
    assert '2 folios agregados y 2 quitados (vuelven a estar disponibles)' in pagina.content()


def test_centro_filtrar_por_anio_conserva_la_pestana(pagina, base_url):
    pagina.goto(f'{base_url}/centros/1/detail')
    pagina.click('#tablink-devueltos')
    pagina.select_option('#anioCert', '')
    pagina.click('#filtro-centro button[type=submit]')
    pagina.wait_for_url('**anioCert=#tab-devueltos')
    expect(pagina.locator('#tab-devueltos')).to_be_visible()
    for boton in ('#btn-export-excel', '#btn-export-pdf'):
        expect(pagina.locator(boton)).to_have_attribute('href', re.compile(r'anioCert=&vista=devueltos$'))
    # La pestaña por defecto va sin fragmento (el navegador enfocaría la tabla).
    pagina.click('#tablink-pendientes')
    pagina.click('#filtro-centro button[type=submit]')
    pagina.wait_for_url('**/detail?anioCert=')
    expect(pagina.locator('#tab-pendientes')).to_be_visible()


def test_perfil_foto_se_reduce_antes_de_subir(pagina, base_url, tmp_path):
    from PIL import Image
    grande = tmp_path / 'grande.png'
    Image.effect_noise((1600, 1200), 80).save(grande)
    assert grande.stat().st_size > 200 * 1024  # sin reducir, el servidor la rechazaría

    pagina.goto(f'{base_url}/dashboard/')
    pagina.click('nav.navbar a[href="/perfil/"]')
    pagina.set_input_files('#foto', str(grande))
    expect(pagina.locator('#foto-previa img')).to_have_attribute('src', re.compile('^blob:'))
    pagina.locator('form[enctype] [type=submit]').click()
    expect(pagina.get_by_text('Perfil actualizado.')).to_be_visible()
    foto = pagina.locator('nav.navbar img[data-avatar]')
    expect(foto).to_be_visible()
    assert foto.evaluate('i => [i.naturalWidth, i.naturalHeight]') == [256, 256]


def test_usuarios_en_linea_lista_al_pasar_el_mouse(pagina, base_url):
    pagina.goto(f'{base_url}/dashboard/')
    panel = pagina.locator('#usuarios-en-linea-panel')
    yo = panel.locator('li', has_text='(usted)')
    expect(panel).to_be_hidden()
    pagina.hover('#usuarios-en-linea button')
    expect(yo.locator('img')).to_be_visible()  # la foto que subió la prueba anterior
    yo.hover()                                 # el mouse entra al panel sin cerrarlo
    expect(panel).to_be_visible()
    pagina.keyboard.press('Escape')
    expect(panel).to_be_hidden()
