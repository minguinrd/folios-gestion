"""Módulo /temas: catálogo con contraste suficiente, acceso admin y aplicación global."""

import re

import pytest

from app.models.audit_log import AuditLog
from app.models.marca import get_marca
from app.services.temas import TEMA_DEFECTO, TEMAS, tema

FONDO_CLARO = '#F8FAFC'  # --bs-body-bg
TEXTO_OSCURO = '#E2E8F0'  # --bs-body-color en oscuro
TENUE_OSCURO = '#94A3B8'  # .text-muted en oscuro


def _luminancia(hex_color):
    canales = [int(hex_color.lstrip('#')[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    r, g, b = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in canales]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contraste(a, b):
    claro, oscuro = sorted((_luminancia(a), _luminancia(b)), reverse=True)
    return (claro + 0.05) / (oscuro + 0.05)


@pytest.mark.parametrize('clave', TEMAS)
def test_cada_tema_cumple_contraste_aa(clave):
    t = TEMAS[clave]
    pares = [
        ('#FFFFFF', t['primary'], 'texto de botón sobre primary'),
        ('#FFFFFF', t['primary_dark'], 'texto de botón en hover'),
        (t['sidebar_text'], t['sidebar_bg'], 'texto del menú'),
        (t['sidebar_text_dim'], t['sidebar_bg'], 'texto tenue del menú'),
        ('#FFFFFF', t['sidebar_bg'], 'título del menú (text-white)'),
        (t['primary'], FONDO_CLARO, 'enlace en tema claro'),
        # Modo oscuro: superficies teñidas con el tema (_oscuros)
        (TEXTO_OSCURO, t['dark_bg'], 'texto en oscuro'),
        (TEXTO_OSCURO, t['dark_surface'], 'texto sobre cards/tablas en oscuro'),
        (TENUE_OSCURO, t['dark_surface'], 'texto tenue sobre cards en oscuro'),
        (t['link_dark'], t['dark_bg'], 'enlace / text-primary en oscuro'),
        (t['link_dark'], t['dark_surface'], 'botón delineado sobre card en oscuro'),
        (t['sidebar_text'], t['dark_sidebar'], 'texto del menú en oscuro'),
        (t['sidebar_text_dim'], t['dark_sidebar'], 'texto tenue del menú en oscuro'),
    ]
    for a, b, que in pares:
        assert _contraste(a, b) >= 4.5, f'{clave}: {que} {a} sobre {b} = {_contraste(a, b):.2f}'


def test_clave_desconocida_cae_al_defecto():
    assert tema(None)['clave'] == TEMA_DEFECTO
    assert tema('no-existe')['clave'] == TEMA_DEFECTO
    assert tema('grafito')['primary_rgb'] == '51, 65, 85'


def test_operador_no_accede(auth_client):
    assert auth_client.get('/temas/').status_code == 302
    assert auth_client.post('/temas/', data={'tema': 'grafito'}).status_code == 302
    assert get_marca().tema is None


def test_admin_ve_todos_los_temas_con_el_actual_marcado(admin_client):
    html = admin_client.get('/temas/').get_data(as_text=True)
    for t in TEMAS.values():
        assert t['nombre'] in html
    marcados = re.findall(r'<input[^>]*\bchecked\b[^>]*>', html)
    assert len(marcados) == 1 and f'value="{TEMA_DEFECTO}"' in marcados[0]


def test_tema_por_defecto_no_inyecta_estilos(admin_client):
    html = admin_client.get('/dashboard/').get_data(as_text=True)
    assert '--sidebar-bg:' not in html
    assert '<meta name="theme-color" content="#1E40AF">' in html


def test_aplicar_tema_cambia_toda_la_app_y_audita(admin_client):
    resp = admin_client.post('/temas/', data={'tema': 'verde_salud'})
    assert resp.status_code == 302
    assert get_marca().tema == 'verde_salud'

    html = admin_client.get('/dashboard/').get_data(as_text=True)
    assert '--primary: #047857;' in html
    assert '--sidebar-bg: #022C22;' in html
    assert f"--dark-bg: {TEMAS['verde_salud']['dark_bg']};" in html  # oscuro teñido del tema
    assert '<meta name="theme-color" content="#047857">' in html
    assert admin_client.get('/manifest.webmanifest').get_json()['theme_color'] == '#047857'

    log = AuditLog.query.filter_by(tabla='marca_config').one()
    assert log.datos_anteriores == {'tema': TEMA_DEFECTO}
    assert log.datos_nuevos == {'tema': 'verde_salud'}


def test_tema_fuera_de_catalogo_se_rechaza(admin_client):
    resp = admin_client.post('/temas/', data={'tema': '#ff0000;}body{display:none'})
    assert resp.status_code == 200
    assert get_marca().tema is None
    assert AuditLog.query.filter_by(tabla='marca_config').count() == 0
