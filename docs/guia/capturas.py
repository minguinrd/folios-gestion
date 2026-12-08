"""Genera las capturas de la guía del operador (docs/guia/img/*.png).

Levanta el servidor de demostración de las pruebas E2E (SQLite sembrada con
datos ficticios: nunca toca la base real) y recorre la app como `operador`.
Las capturas llevan números rojos que la guía explica.

    venv/bin/python docs/guia/capturas.py
"""
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
from datetime import date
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
    // abajo: bajo el elemento; dentro: a la derecha, dentro de un campo; esq: esquina sup. izq. dentro (bloques grandes)
    let dx = -14, dy = -14;
    if (pos === 'abajo') { dx = 0; dy = r.height + 8; }
    else if (pos === 'dentro') { dx = r.width - 62; dy = (r.height - 26) / 2; }
    else if (pos === 'arriba') { dx = 8; dy = 8; }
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
            capturar(page, base)
            nav.close()
    finally:
        proc.terminate()
        proc.wait(timeout=10)


def foto(page, nombre, marcas=(), completa=False, clip_sel=None, toast=False):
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
    if clip_sel:
        page.locator(clip_sel).first.screenshot(path=destino)
    else:
        page.screenshot(path=destino)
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
                                     ('form[action*=logout] button', 3, 'abajo')],
         clip_sel='nav.navbar')

    # 3. Folios
    page.goto(f'{base}/folios/')
    foto(page, '04-folios-lista', [('#estado', 1, 'dentro'), ('#digitado', 2, 'dentro'),
                                   ('#busqueda', 3, 'dentro'), ('#exportExcel', 4, 'abajo'),
                                   ('#folios-table', 5, 'arriba')])
    page.goto(f'{base}/folios/?estado=entregado&digitado=no&escaneado=no')
    foto(page, '05-folios-filtrados', [('#estado', 1, 'dentro'), ('#digitado', 2, 'dentro'),
                                       ('#escaneado', 3, 'dentro')])
    page.goto(f'{base}/folios/?estado=entregado')
    page.locator('#folios-table tbody tr a').first.click()
    foto(page, '06-folio-detalle', completa=True)
    page.click('summary:has-text("Transferir")')
    page.fill('textarea[name=motivo]', 'El centro original ya no usa este tipo de certificado.')
    foto(page, '14-folio-transferir', [('select[name=centroDestino]', 1, 'dentro'),
                                       ('textarea[name=motivo]', 2, 'dentro')])
    page.goto(f'{base}/folios/?estado=entregado')
    page.click('[data-editar-estado] >> nth=0')
    page.wait_for_selector('#statusModal', state='visible')
    foto(page, '07-folio-estado', [('#modal-digitado', 1, 'arriba'), ('#modal-escaneado', 2, 'arriba'),
                                   ('#btn-save-status', 3, 'abajo')])
    page.keyboard.press('Escape')

    # 4. Nueva entrega
    page.goto(f'{base}/entregas/create')
    page.evaluate("document.querySelector('#fechaEntrega')._flatpickr.setDate(new Date(), true)")
    page.select_option('#centroId', label='Hospital Central')
    page.fill('#recibidoPor', 'María Pérez')
    page.select_option('#tipo-select', label='Defunciones')
    page.wait_for_function("() => document.querySelectorAll('#folio-select option').length > 5")
    page.fill('#rango-desde', '1100')
    page.fill('#rango-hasta', '1119')
    page.click('#rango-aplicar')
    foto(page, '08-entrega-nueva', [('#fechaEntrega', 1, 'dentro'), ('#centroId', 2, 'dentro'),
                                    ('#recibidoPor', 3, 'dentro'), ('#tipo-select', 4, 'dentro'),
                                    ('#rango-desde', 5, 'dentro'), ('#folio-resumen', 6, 'arriba'),
                                    ('form[data-loading] [type=submit]', 7, 'abajo')], completa=True)
    page.click('form[data-loading] [type=submit]')
    foto(page, '09-entrega-lista', toast=True)

    # 5. Nueva devolución (del centro con 12 pendientes)
    page.goto(f'{base}/devoluciones/create')
    page.select_option('#centro-select', label='Hospital Central')
    page.select_option('#tipo-select', label='Defunciones')
    page.wait_for_function("() => document.querySelectorAll('#folio-select option').length > 3")
    page.locator('#folio-select option').nth(0).click()
    page.locator('#folio-select option').nth(2).click(modifiers=['Shift'])
    foto(page, '10-devolucion-nueva', [('#centro-select', 1, 'dentro'), ('#tipo-select', 2, 'dentro'),
                                       ('#folio-select', 3, 'arriba'), ('#fechaDevolucion', 4, 'dentro'),
                                       ('#en-blanco', 5, 'arriba'), ('form[data-loading] [type=submit]', 6, 'abajo')], completa=True)

    # 6. Centros y reportes
    page.goto(f'{base}/centros/')
    foto(page, '11-centros', completa=False)
    page.click('table a:has-text("Hospital Central")')
    foto(page, '12-centro-detalle', completa=True)
    page.goto(f'{base}/reportes/?anioCert=2026&estado=entregado')
    page.click('#filterForm [type=submit]') if page.locator('#filterForm [type=submit]').count() else None
    foto(page, '13-reportes', [('#exportExcel', 1, 'abajo'), ('#exportPdf', 2, 'abajo')])


if __name__ == '__main__':
    main()
