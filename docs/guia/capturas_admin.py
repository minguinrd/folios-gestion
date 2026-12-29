"""Genera las capturas de la guía del ADMINISTRADOR (docs/guia/img/a*.png).

Igual que capturas.py (servidor de demostración sobre SQLite sembrada, nunca
la base real), pero entra como `admin` y ejecuta acciones reales —crear una
recepción, un centro, un usuario, subir escaneos— para que la auditoría y los
listados tengan contenido. Los Excel de ejemplo se generan al vuelo.

    venv/bin/python docs/guia/capturas_admin.py          # todas
    venv/bin/python docs/guia/capturas_admin.py memos    # solo menú y memorándums
"""
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import date

from openpyxl import Workbook
from PIL import Image
from playwright.sync_api import sync_playwright

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(os.path.dirname(AQUI))
sys.path.insert(0, AQUI)
sys.path.insert(0, RAIZ)
import capturas  # noqa: E402
from capturas import CLAVE, foto  # noqa: E402


def excel(ruta, cabecera, filas):
    wb = Workbook()
    ws = wb.active
    ws.append(cabecera)
    for f in filas:
        ws.append(f)
    wb.save(ruta)
    return ruta


def jpg(ruta):
    Image.new('RGB', (300, 400), (235, 235, 235)).save(ruta, 'JPEG')
    return ruta


def main():
    directorio = tempfile.mkdtemp(prefix='guia_admin_')
    puerto = capturas.puerto_libre()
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
            (capturar_memos if sys.argv[1:] == ['memos'] else capturar)(page, base, directorio)
            nav.close()
    finally:
        proc.terminate()
        proc.wait(timeout=10)


def ir(page, base, ruta):
    page.goto(base + ruta)
    page.wait_for_load_state('networkidle')


def capturar(page, base, tmp):
    # --- Entrar como administrador
    page.goto(f'{base}/auth/login')
    page.fill('input[name=username]', 'admin')
    page.fill('input[name=password]', CLAVE)
    page.click('[type=submit]')
    page.wait_for_url(re.compile(r'/dashboard/'))

    # 1. Menú de administrador
    menu_admin(page)

    # 2. Recepción: lista y nueva recepción
    ir(page, base, '/recepcion/')
    foto(page, 'a02-recepcion-lista', [('a[href*="export/excel"]', 1, 'abajo'),
                                       ('a[href$="/recepcion/create"]', 2, 'abajo'),
                                       ('a[href$="/recepcion/importar"]', 3, 'abajo'),
                                       ('tbody tr:first-child td:last-child', 4, 'abajo')])
    ir(page, base, '/recepcion/create')
    fila = page.locator('tbody[data-fila]').first
    fila.locator('[data-campo=tipo]').select_option(label='Defunciones')
    fila.locator('[data-campo=anio]').fill('2026')
    fila.locator('[data-campo=desde]').fill('1200')
    fila.locator('[data-campo=hasta]').fill('1299')
    page.evaluate("document.activeElement.blur()")
    page.wait_for_timeout(700)  # aviso de solape en vivo
    foto(page, 'a03-recepcion-nueva', [('#fecha', 1, 'dentro'),
                                       ('tbody[data-fila] [data-campo=tipo]', 2, 'dentro'),
                                       ('tbody[data-fila] [data-campo=anio]', 3, 'dentro'),
                                       ('tbody[data-fila] [data-campo=desde]', 4, 'dentro'),
                                       ('tbody[data-fila] [data-campo=hasta]', 5, 'dentro'),
                                       ('tbody[data-fila] [data-campo=mensaje]', 6, 'abajo'),
                                       ('#factura-agregar', 7, 'abajo'), ('[name=submit]', 8, 'esquina')], completa=True)
    page.click('[name=submit]')
    page.click('.swal2-confirm')
    page.wait_for_url(re.compile(r'/recepcion/$'))

    # 3. Importar recepciones: vista previa con una fila válida y otra inválida
    ir(page, base, '/recepcion/importar')
    x = excel(os.path.join(tmp, 'recepciones.xlsx'),
              ['fecha', 'anioCert', 'tipoCert', 'folioInicial', 'folioFinal', 'usuario'],
              [[date.today(), 2026, 'Nacimientos Nacionales', 1200, 1299, 'admin'],
               [date.today(), 2026, 'Matrimonios', 1, 100, 'admin'],
               [date.today(), 2026, 'Defunciones', 1250, 1320, 'admin']])
    page.set_input_files('[name=archivo]', x)
    page.click('[name=submit]')
    page.wait_for_load_state('networkidle')
    foto(page, 'a04-importar-previa', completa=True)

    # 4. Folios: menú Validar, e importar "digitado" con vista previa
    ir(page, base, '/folios/')
    page.click('#menu-validar')
    page.wait_for_selector('.dropdown-menu.show')
    foto(page, 'a05-folios-validar', [('#menu-validar', 1, 'esquina'),
                                      ('.dropdown-menu a[href$="/folios/importar"]', 2, 'dentro'),
                                      ('.dropdown-menu a[href*="importar-nulos"]', 3, 'dentro'),
                                      ('#btn-validar-escaneados', 4, 'dentro')])
    page.keyboard.press('Escape')
    ir(page, base, '/folios/importar')
    x = excel(os.path.join(tmp, 'digitados.xlsx'), ['folio', 'anio', 'tipo'],
              [[1100, 2026, 'Defunciones'], [1101, 2026, 'Defunciones'],
               [1000, None, None], [9999, 2026, 'Defunciones']])
    page.set_input_files('[name=archivo]', x)
    page.click('[name=submit]')
    page.wait_for_load_state('networkidle')
    foto(page, 'a06-folios-importar-previa', completa=True)

    # 4b. Transferir un folio entregado (solo admin o permiso folios.transferir)
    ir(page, base, '/folios/?estado=entregado')
    page.locator('#folios-table tbody tr a').first.click()
    page.click('summary:has-text("Transferir")')
    page.fill('textarea[name=motivo]', 'El centro original ya no usa este tipo de certificado.')
    foto(page, 'a31-folio-transferir', [('button:has(.fa-exclamation-triangle)', 1, 'abajo'),
                                        ('select[name=centroDestino]', 2, 'dentro'),
                                        ('textarea[name=motivo]', 3, 'dentro')])

    # 5. Escaneos: formulario y resultado
    ir(page, base, '/escaneos/subir')
    page.select_option('[name=tipo]', label='Defunciones')
    archivos = [jpg(os.path.join(tmp, '1100.jpg')), jpg(os.path.join(tmp, '1101.jpg')),
                jpg(os.path.join(tmp, '1102.jpg'))]
    page.set_input_files('[name=archivos]', archivos)
    foto(page, 'a07-escaneos', [('[name=anio]', 1, 'dentro'), ('[name=tipo]', 2, 'dentro'),
                                ('[name=archivos]', 3, 'abajo'), ('[name=submit]', 4, 'abajo')])
    page.click('[name=submit]')
    page.wait_for_selector('text=Marcado')
    foto(page, 'a08-escaneos-resultado', completa=True, toast=True)

    # 5b. BIRMM: captura por teclado, folio nulo, importar y listado
    ir(page, base, '/defunciones/capturar')
    for numero, edad, p14, p22 in (('1000', '31', '1', '6'), ('1001', '27', '5', '2'), ('1002', '45', '3', '6')):
        page.fill('#captura-folio', numero)
        page.press('#captura-folio', 'Enter')
        page.wait_for_selector('#captura-datos:not([disabled])')
        page.fill('#captura-edad', edad)
        page.press('#captura-edad', 'Enter')
        page.press('#captura-p14', p14)
        page.press('#captura-p14', 'Enter')
        page.press('#captura-p22', p22)
        page.press('#captura-p22', 'Enter')
        page.wait_for_selector(f'#captura-recientes a:text-is("{numero}")')
        page.wait_for_load_state('networkidle')
    page.fill('#captura-folio', '1003')
    page.press('#captura-folio', 'Enter')
    page.wait_for_selector('#captura-datos:not([disabled])')
    page.fill('#captura-edad', '38')
    page.press('#captura-edad', 'Enter')
    page.press('#captura-p14', '2')
    page.press('#captura-p14', 'Enter')
    page.press('#captura-p22', '6')
    foto(page, 'a26-defunciones-captura', [('#captura-anio', 1, 'dentro'), ('#captura-tipo', 2, 'dentro'),
                                           ('#captura-folio', 3, 'dentro'), ('#captura-panel', 4, 'dentro'),
                                           ('#captura-edad', 5, 'dentro'), ('#captura-p14', 6, 'dentro'),
                                           ('#captura-p22', 7, 'dentro'), ('#captura-guardar', 8, 'abajo'),
                                           ('#captura-recientes', 9, 'dentro')], completa=True)
    page.fill('#captura-folio', '1040')
    page.press('#captura-folio', 'Enter')
    page.wait_for_selector('#captura-bloqueo:not(.d-none)')
    foto(page, 'a27-defunciones-nulo', [('#captura-bloqueo', 1, 'dentro')])
    ir(page, base, '/defunciones/importar')
    x = excel(os.path.join(tmp, 'defunciones.xlsx'), ['folio', 'edad', 'pregunta14', 'pregunta22', 'anio', 'tipo'],
              [[1004, 28, 5, 6, 2026, 'Defunciones'], [1000, 32, 1, 6, 2026, 'Defunciones'],
               [1002, 45, 3, 6, 2026, 'Defunciones'], [1040, 30, 6, 6, 2026, 'Defunciones'],
               [1005, '45 años', 2, 6, 2026, 'Defunciones']])
    page.set_input_files('[name=archivo]', x)
    page.click('[name=submit]')
    page.wait_for_load_state('networkidle')
    foto(page, 'a28-defunciones-importar-previa', completa=True)
    ir(page, base, '/defunciones/?anioCert=2026')
    foto(page, 'a25-defunciones-lista', [('.btn-group', 1, 'abajo'), ('a[href$="/defunciones/importar"]', 2, 'abajo'),
                                         ('#page-content-wrapper a[href$="/defunciones/capturar"]', 3, 'abajo'),
                                         ('#centroId', 4, 'dentro'), ('#pregunta14', 5, 'dentro'),
                                         ('tbody tr:first-child td:last-child', 6, 'esquina')])
    ir(page, base, '/certificados/1/edit')
    foto(page, 'a29-certificado-captura', [('[name=captura_defuncion]', 1, 'arriba')])

    # 6. Memorándums: listado e importación de reservados
    memos_admin(page, base)

    # 7. Centros
    ir(page, base, '/centros/')
    foto(page, 'a10-centros-admin', [('a[href$="/centros/create"]', 1, 'abajo'),
                                     ('a[href$="/centros/importar"]', 2, 'abajo'),
                                     ('a[href$="/objetivos/importar"]', 3, 'abajo'),
                                     ('tbody tr:first-child td:last-child', 4, 'abajo')])
    ir(page, base, '/centros/create')
    page.fill('[name=name]', 'CPN Sur')
    page.fill('[name=telefono]', '809-555-0142')
    page.fill('[name=direccion]', 'Calle Duarte 12, Santiago')
    foto(page, 'a11-centro-nuevo', [('[name=name]', 1, 'dentro'), ('[name=telefono]', 2, 'dentro'),
                                    ('[name=direccion]', 3, 'dentro'), ('[name=submit]', 4, 'abajo')])
    page.click('[name=submit]')
    page.wait_for_load_state('networkidle')
    ir(page, base, '/centros/1/objetivos')
    page.fill('#objetivo_1', '40')
    foto(page, 'a12-centro-objetivos', [('#objetivo_1', 1, 'dentro'), ('#objetivo_2', 2, 'dentro'),
                                        ('button:has-text("Guardar objetivos")'.replace(':has-text("Guardar objetivos")', '.btn-primary'), 3, 'abajo')])
    page.click('.btn-primary')
    page.wait_for_load_state('networkidle')
    ir(page, base, '/centros/importar')
    foto(page, 'a13-centros-importar', [('a[href*="plantilla"]', 1, 'abajo'), ('[name=archivo]', 2, 'abajo')])

    # 8. Tipos de certificado
    ir(page, base, '/certificados/')
    foto(page, 'a14-certificados', [('a[href$="/certificados/create"]', 1, 'abajo'),
                                    ('tbody tr:first-child td:last-child', 2, 'abajo')])
    ir(page, base, '/certificados/create')
    page.fill('[name=name]', 'Matrimonios')
    page.fill('[name=descripcion]', 'Actas de matrimonio civil')
    foto(page, 'a15-certificado-nuevo', [('[name=name]', 1, 'dentro'), ('[name=descripcion]', 2, 'dentro'),
                                         ('[name=color]', 3, 'abajo'), ('[name=submit]', 4, 'abajo')])

    # 9. Usuarios y permisos
    ir(page, base, '/usuarios/create')
    page.fill('[name=name]', 'María Pérez')
    page.fill('[name=username]', 'mperez')
    page.fill('[name=email]', 'mperez@ejemplo.com')
    page.fill('[name=password]', 'Clave-Maria-2026')
    page.fill('[name=confirm_password]', 'Clave-Maria-2026')
    foto(page, 'a16-usuario-nuevo', [('[name=name]', 1, 'dentro'), ('[name=username]', 2, 'dentro'),
                                     ('[name=password]', 3, 'dentro'), ('[name=rol]', 4, 'dentro'),
                                     ('[name=submit]', 5, 'abajo')])
    page.click('[name=submit]')
    page.wait_for_load_state('networkidle')
    foto(page, 'a17-usuarios-lista', [('a[href$="/usuarios/create"]', 1, 'abajo'),
                                      ('tbody tr:nth-child(2) td:nth-child(4)', 2, 'esquina'),
                                      ('tbody tr:nth-child(2) td:last-child', 3, 'abajo')])
    ir(page, base, '/permisos/')
    foto(page, 'a18-permisos-lista', [('tbody tr:nth-child(2) td:last-child', 1, 'abajo')])
    ir(page, base, '/permisos/2')
    page.check('#permiso_centros_ver')
    page.check('#permiso_escaneos_subir')
    foto(page, 'a19-permisos-usuario', [('[name=rol]', 1, 'dentro'), ('[name=activo]', 2, 'dentro'),
                                        ('#permiso_centros_ver', 3, 'arriba'),
                                        ('#permiso_escaneos_subir', 4, 'arriba')], completa=True)

    # 10. Control: auditoría e inspecciones
    ir(page, base, '/auditoria/')
    foto(page, 'a20-auditoria', [('#user_id', 1, 'dentro'), ('#accion', 2, 'dentro'),
                                 ('#tabla', 3, 'dentro'), ('#tableSearch', 4, 'dentro'),
                                 ('#auditoria-table', 5, 'arriba')])
    ir(page, base, '/inspecciones/')
    foto(page, 'a21-inspecciones', [('.card', 1, 'arriba')])

    # 11. Marca, copias, sincronización
    ir(page, base, '/marca/')
    foto(page, 'a22-marca', [('[name=nombre]', 1, 'dentro'), ('[name=institucion]', 2, 'dentro'),
                             ('[name=logo]', 3, 'abajo'), ('[name=submit]', 4, 'abajo')])
    ir(page, base, '/temas/')
    foto(page, 'a32-temas', [('#tablink-colores', 1, 'esquina'), ('#tablink-fuentes', 2, 'esquina'),
                             ('.tema-card', 3, 'arriba')])
    ir(page, base, '/backup/')
    foto(page, 'a23-copias', [('a[href*="descargar"]', 1, 'abajo'), ('[name=archivo]', 2, 'dentro'),
                              ('[name=submit]', 3, 'abajo')])
    ir(page, base, '/sincronizacion/')
    foto(page, 'a24-sincronizacion', [('form[action*="sincronizar"] button', 1, 'abajo'),
                                      ('[name=activo]', 2, 'dentro'),
                                      ('[name=frecuencia_minutos]', 3, 'dentro')])


def menu_admin(page):
    # Acordeón: cada sección es un <details>; al cargar solo está abierta la activa.
    foto(page, 'a01-menu-admin', [('nav details:nth-of-type(1) > summary', 1, 'dentro'),
                                  ('nav details:nth-of-type(2) > summary', 2, 'dentro'),
                                  ('nav details:nth-of-type(3) > summary', 3, 'dentro')])


def memos_admin(page, base):
    ir(page, base, '/entregas/memos')
    foto(page, 'a30-memos-lista', [('a[href$="/memos/nuevo"]', 1, 'abajo'),
                                   ('a[href$="/memos/importar"]', 2, 'abajo')])
    ir(page, base, '/entregas/memos/importar')
    foto(page, 'a09-memos-importar', [('a[href*="plantilla"]', 1, 'abajo'), ('[name=archivo]', 2, 'abajo')])


def capturar_memos(page, base, tmp):
    """Solo lo que cambió con los memorándums: menú en acordeón y Memorándums."""
    page.goto(f'{base}/auth/login')
    page.fill('input[name=username]', 'admin')
    page.fill('input[name=password]', CLAVE)
    page.click('[type=submit]')
    page.wait_for_url(re.compile(r'/dashboard/'))
    menu_admin(page)
    memos_admin(page, base)


if __name__ == '__main__':
    main()
