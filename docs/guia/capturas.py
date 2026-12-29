"""Genera las capturas de la guía del operador (docs/guia/img/*.png).

Levanta el servidor de demostración de las pruebas E2E (SQLite sembrada con
datos ficticios: nunca toca la base real) y recorre la app como `operador`.
Las capturas llevan números rojos que la guía explica.

    venv/bin/python docs/guia/capturas.py          # todas
    venv/bin/python docs/guia/capturas.py memos    # solo menú, memorándums y entregas
"""
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

from playwright.sync_api import sync_playwright

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
IMG = os.path.join(RAIZ, 'docs', 'guia', 'img')
sys.path.insert(0, RAIZ)
from tests.e2e.servidor import CLAVE  # noqa: E402

# Marcadores numerados: círculo rojo + contorno sobre el elemento.
JS_MARCAR = """
(items) => {
  document.querySelectorAll('.guia-marca').forEach(e => e.remove());
  items.forEach(([sel, n, pos]) => {
    const el = document.querySelector(sel);
    if (!el) { console.warn('sin elemento', sel); return; }
    const r = el.getBoundingClientRect();
    const x = r.left + window.scrollX, y = r.top + window.scrollY;
    const caja = document.createElement('div');
    caja.className = 'guia-marca';
    caja.style.cssText = `position:absolute;left:${x-3}px;top:${y-3}px;width:${r.width+6}px;`+
      `height:${r.height+6}px;border:3px solid #e11d48;border-radius:6px;pointer-events:none;z-index:99998;`;
    const c = document.createElement('div');
    c.className = 'guia-marca';
    // abajo: bajo el elemento; dentro: a la derecha, dentro de un campo; arriba: esquina sup. der. de un
    // bloque (no tapa su título) o, si es muy pequeño (casilla), a su izquierda
    let dx = -14, dy = -14;
    if (pos === 'abajo') { dx = 0; dy = r.height + 8; }
    else if (pos === 'dentro') { dx = r.width - 62; dy = (r.height - 26) / 2; }
    else if (pos === 'arriba') { dx = r.width < 60 ? -36 : r.width - 34; dy = r.width < 60 ? (r.height - 26) / 2 : 8; }
    c.textContent = n;
    c.style.cssText = `position:absolute;left:${x+dx}px;top:${y+dy}px;width:26px;height:26px;`+
      `border-radius:50%;background:#e11d48;color:#fff;font:700 14px/26px Arial,sans-serif;`+
      `text-align:center;box-shadow:0 1px 4px rgba(0,0,0,.4);pointer-events:none;z-index:99999;`;
    document.body.append(caja, c);
  });
}
"""


def puerto_libre():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def main():
    os.makedirs(IMG, exist_ok=True)
    directorio = tempfile.mkdtemp(prefix='guia_')
    puerto = puerto_libre()
    proc = subprocess.Popen([sys.executable, '-m', 'tests.e2e.servidor', str(puerto), directorio],
                            cwd=RAIZ, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    base = f'http://127.0.0.1:{puerto}'
    try:
        for _ in range(150):
            try:
                urllib.request.urlopen(base + '/health', timeout=1)
                break
            except OSError:
                time.sleep(0.2)
        with sync_playwright() as p:
            nav = p.chromium.launch()
            ctx = nav.new_context(viewport={'width': 1366, 'height': 820}, locale='es-DO',
                                  device_scale_factor=1.5)
            page = ctx.new_page()
            page.set_default_timeout(10000)
            # El servidor E2E le da BIRMM al operador: la guía muestra el menú por defecto.
            permiso_operador(nav, base, 'defunciones_capturar', False)
            if sys.argv[1:] == ['memos']:
                capturar_memos(page, base)
            else:
                capturar(page, base)
                permiso_operador(nav, base, 'centros_ver', True)
                capturar_centros(page, base)
            nav.close()
    finally:
        proc.terminate()
        proc.wait(timeout=10)


def permiso_operador(nav, base, permiso, conceder):
    """Concede o retira un permiso al usuario `operador` (id 2) con una sesión de admin aparte."""
    ctx = nav.new_context()
    page = ctx.new_page()
    entrar(page, base, 'admin')
    page.goto(f'{base}/permisos/2')
    page.set_checked(f'#permiso_{permiso}', conceder)
    page.click('main [name=submit], #page-content-wrapper [name=submit]')
    page.wait_for_url(re.compile(r'/permisos/$'))
    ctx.close()


def foto(page, nombre, marcas=(), completa=False, recorte=None, toast=False):
    page.wait_for_load_state('networkidle')
    page.wait_for_timeout(700)  # animaciones de gráficos/modales
    if not toast:
        page.evaluate("document.querySelectorAll('.app-toast').forEach(e => e.remove())")
    if completa:
        # Viewport tan alto como la página: el menú lateral (100vh) llega hasta abajo.
        alto = page.evaluate("document.documentElement.scrollHeight")
        page.set_viewport_size({'width': 1366, 'height': max(alto, 820)})
        page.wait_for_timeout(300)
    if marcas:
        page.evaluate(JS_MARCAR, [list(m) if len(m) == 3 else [m[0], m[1], 'arriba'] for m in marcas])
    destino = os.path.join(IMG, nombre + '.png')
    page.screenshot(path=destino, clip=recorte)
    page.evaluate("document.querySelectorAll('.guia-marca').forEach(e => e.remove())")
    if completa:
        page.set_viewport_size({'width': 1366, 'height': 820})
    print('  ✓', nombre)


def capturar(page, base):
    # 1. Login
    page.goto(f'{base}/auth/login')
    foto(page, '01-login', [('input[name=username]', 1), ('input[name=password]', 2),
                            ('form [type=submit]', 3)])
    page.fill('input[name=username]', 'operador')
    page.fill('input[name=password]', CLAVE)
    page.click('[type=submit]')
    page.wait_for_url(re.compile(r'/dashboard/'))

    # 2. Dashboard y barra superior
    foto(page, '02-dashboard', [('#sidebar-wrapper nav', 1, 'abajo'), ('.kpi-card', 2, 'arriba'),
                                ('#usuarios-en-linea', 3, 'abajo'), ('#theme-toggle', 4, 'abajo')])
    foto(page, '03-barra-superior', [('#usuarios-en-linea', 1, 'abajo'), ('#theme-toggle', 2, 'abajo'),
                                     ('nav.navbar a[href="/perfil/"]', 3, 'abajo'),
                                     ('form[action*=logout] button', 4, 'abajo')],
         recorte={'x': 260, 'y': 0, 'width': 1106, 'height': 92})

    page.goto(f'{base}/perfil/')
    foto(page, '15-perfil', [('#foto', 1, 'dentro'), ('#name', 2, 'dentro'),
                             ('form[enctype] [type=submit]', 3, 'abajo'), ('#clave-actual', 4, 'dentro'),
                             ('form[action$=contrasena] [type=submit]', 5, 'abajo')])

    # 3. Estados (la lista de folios)
    page.goto(f'{base}/folios/')
    foto(page, '04-folios-lista', [('#estado', 1, 'dentro'), ('#digitado', 2, 'dentro'),
                                   ('#busqueda', 3, 'dentro'), ('#exportExcel', 4, 'abajo'),
                                   ('#folios-table tbody tr:first-child td:first-child', 5, 'esquina'),
                                   ('#folios-table tbody tr:first-child td:last-child', 6, 'esquina')])
    page.goto(f'{base}/folios/?estado=devuelto&digitado=no&escaneado=no')
    foto(page, '05-folios-filtrados', [('#estado', 1, 'dentro'), ('#digitado', 2, 'dentro'),
                                       ('#escaneado', 3, 'dentro')])
    page.goto(f'{base}/folios/?estado=entregado')
    page.locator('#folios-table tbody tr a').first.click()
    foto(page, '06-folio-detalle', completa=True)
    page.goto(f'{base}/folios/')
    page.click('[data-marcar-digitados]')
    page.wait_for_selector('#md-lista input')
    for i in range(3):
        page.locator('#md-lista input').nth(i).check()
    foto(page, '07-marcar-digitados', [('#md-centro', 1, 'dentro'), ('#md-lista', 2, 'arriba'),
                                       ('.swal2-confirm', 3, 'abajo')])
    page.keyboard.press('Escape')

    # 4. Memorándum y entregas (con y sin memo) y su conduce
    memos_y_entregas(page, base)

    # 5. Nueva devolución (del centro con 12 pendientes)
    page.goto(f'{base}/devoluciones/create')
    page.select_option('#centro-select', label='Hospital Central')
    page.evaluate("document.querySelector('#fechaDevolucion')._flatpickr.setDate(new Date(), true)")
    fila = page.locator('#factura-items tbody[data-fila]').first
    fila.locator('[data-campo=tipo]').select_option(label='Defunciones')
    fila.locator('[data-campo=anio]').select_option('2026')
    page.wait_for_timeout(500)
    fila.locator('[data-campo=desde]').fill('1018')
    fila.locator('[data-campo=hasta]').fill('1022')
    page.wait_for_function("() => /5 de 5/.test(document.body.innerText)")
    page.evaluate("document.activeElement.blur()")
    foto(page, '10-devolucion-nueva', [('#centro-select', 1, 'dentro'), ('#fechaDevolucion', 2, 'dentro'),
                                       ('#en-blanco', 3, 'arriba'),
                                       ('tbody[data-fila] [data-campo=desde]', 4, 'dentro'),
                                       ('tbody[data-fila] [data-campo=mensaje]', 5, 'abajo'),
                                       ('[data-factura-registrar], form [name=submit]', 6, 'esquina')], completa=True)

    # 6. Reportes
    page.goto(f'{base}/reportes/?anioCert=2026&estado=entregado')
    foto(page, '13-reportes', [('#exportExcel', 1, 'abajo'), ('#exportPdf', 2, 'abajo')])


def capturar_centros(page, base):
    """Centros, con el permiso `centros.ver` ya concedido al operador."""
    page.goto(f'{base}/centros/')
    foto(page, '11-centros')
    page.click('table a:has-text("Hospital Central")')
    foto(page, '12-centro-detalle', [('#filtro-centro #anioCert', 1, 'dentro'),
                                     ('.nav-tabs', 2, 'arriba'),
                                     ('#btn-export-excel', 3, 'abajo')], completa=True)


def entrar(page, base, usuario='operador'):
    page.goto(f'{base}/auth/login')
    page.fill('input[name=username]', usuario)
    page.fill('input[name=password]', CLAVE)
    page.click('[type=submit]')
    page.wait_for_url(re.compile(r'/dashboard/'))


def capturar_memos(page, base):
    """Solo lo que cambió con los memorándums: menú y tarjetas, memo, entregas y conduce."""
    entrar(page, base)
    foto(page, '02-dashboard', [('#sidebar-wrapper nav', 1, 'abajo'), ('.kpi-card', 2, 'arriba'),
                                ('#usuarios-en-linea', 3, 'abajo'), ('#theme-toggle', 4, 'abajo')])
    memos_y_entregas(page, base)


def memos_y_entregas(page, base):
    # Memorándum nuevo: reserva Defunciones 2027 5000–5024 para CPN Norte.
    page.goto(f'{base}/entregas/memos/nuevo')
    page.select_option('#centroId', label='CPN Norte')
    fila = page.locator('tbody[data-fila]').first
    fila.locator('[data-campo=tipo]').select_option(label='Defunciones')
    fila.locator('[data-campo=anio]').select_option('2027')
    fila.locator('[data-campo=cantidad]').fill('25')
    page.wait_for_function("() => /25 de 25/.test(document.body.innerText)")
    page.evaluate("document.activeElement.blur()")  # sin el tooltip del campo enfocado
    foto(page, 'm01-memo-nuevo', [('#centroId', 1, 'dentro'), ('tbody[data-fila] [data-campo=tipo]', 2, 'dentro'),
                                  ('tbody[data-fila] [data-campo=cantidad]', 3, 'esquina'),
                                  ('tbody[data-fila] [data-campo=mensaje]', 4, 'abajo'),
                                  ('[data-factura-registrar]', 5, 'esquina')], completa=True)
    page.click('[data-factura-registrar]')
    page.click('.swal2-confirm')
    page.wait_for_url(re.compile(r'/entregas/memos/\d+$'))
    foto(page, 'm02-memo-detalle', [('a[href$="/pdf"]', 1, 'abajo'),
                                    ('a[href$="/editar"]', 2, 'abajo'),
                                    ('#entregar-memo', 3, 'arriba')], completa=True)

    # Nueva entrega aplicando el memorándum: centro y renglones quedan fijos.
    page.goto(f'{base}/entregas/create')
    page.select_option('#memoId', index=1)
    page.wait_for_selector('#aviso-memo:not(.d-none)')
    page.evaluate("document.querySelector('#fechaEntrega')._flatpickr.setDate(new Date(), true)")
    page.fill('#recibidoPor', 'Ana Pérez')
    foto(page, 'm03-entrega-memo', [('#memoId', 1, 'dentro'), ('#centroId', 2, 'dentro'),
                                    ('#aviso-memo', 3, 'arriba'), ('#renglones', 4, 'arriba')], completa=True)

    # Nueva entrega sin memorándum (folios de 2026): formulario de renglones.
    page.goto(f'{base}/entregas/create')
    page.evaluate("document.querySelector('#fechaEntrega')._flatpickr.setDate(new Date(), true)")
    page.select_option('#centroId', label='Hospital Central')
    page.wait_for_selector('#panel-sugeridos:not(.d-none)')
    page.fill('#recibidoPor', 'María Pérez')
    fila = page.locator('#factura-items tbody[data-fila]').first
    fila.locator('[data-campo=tipo]').select_option(label='Defunciones')
    fila.locator('[data-campo=anio]').select_option('2026')
    page.wait_for_function("() => document.querySelector('#factura-items [data-campo=desde]').value")
    page.wait_for_timeout(500)  # el renglón propone «Desde» por su cuenta: escribir después
    fila.locator('[data-campo=desde]').fill('1100')
    fila.locator('[data-campo=hasta]').fill('1119')
    page.wait_for_function("() => /20 de 20/.test(document.body.innerText)")
    page.evaluate("document.activeElement.blur()")
    foto(page, '08-entrega-nueva', [('#fechaEntrega', 1, 'dentro'), ('#centroId', 2, 'dentro'),
                                    ('#recibidoPor', 3, 'dentro'), ('#memoId', 4, 'dentro'),
                                    ('#panel-sugeridos', 5, 'arriba'),
                                    ('#factura-items tbody[data-fila] [data-campo=desde]', 6, 'dentro'),
                                    ('#factura-pie', 7, 'arriba'),
                                    ('[data-factura-registrar]', 8, 'esquina')], completa=True)
    page.click('[data-factura-registrar]')
    page.click('.swal2-confirm')
    page.wait_for_url(re.compile(r'/entregas/\d+$'))
    foto(page, '09-entrega-detalle', [('#conduce-pdf', 1, 'abajo')])
    pdf_a_png(page.request.get(base + page.get_attribute('#conduce-pdf', 'href')).body(), 'm04-conduce')


def pdf_a_png(contenido, nombre):
    """Primera página de un PDF como imagen de la guía (pdftoppm, de poppler)."""
    with tempfile.TemporaryDirectory() as tmp:
        ruta = os.path.join(tmp, 'doc.pdf')
        with open(ruta, 'wb') as f:
            f.write(contenido)
        subprocess.run(['pdftoppm', '-r', '110', '-png', '-singlefile', '-f', '1', ruta,
                        os.path.join(IMG, nombre)], check=True)
    print('  ✓', nombre)


if __name__ == '__main__':
    main()
