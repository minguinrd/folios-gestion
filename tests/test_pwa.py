"""App instalable (PWA): manifest, service worker e íconos para Android e iOS."""
import struct
from pathlib import Path

from app.pwa import MAX_NOMBRE_CORTO, nombre_corto

STATIC = Path(__file__).resolve().parent.parent / 'app' / 'static'


def _tamano_png(ruta):
    datos = ruta.read_bytes()
    assert datos[:8] == b'\x89PNG\r\n\x1a\n'
    return struct.unpack('>II', datos[16:24])


def test_manifest_publico_y_con_campos_de_instalacion(client):
    resp = client.get('/manifest.webmanifest')
    assert resp.status_code == 200
    assert resp.mimetype == 'application/manifest+json'
    m = resp.get_json()
    assert m['name'] and m['short_name']
    assert m['display'] == 'standalone'
    assert m['start_url'] == '/'
    assert m['scope'] == '/'
    tamanos = {(i['sizes'], i['purpose']) for i in m['icons']}
    # Chrome exige 192 y 512; maskable evita el ícono encogido en Android.
    assert {('192x192', 'any'), ('512x512', 'any'), ('512x512', 'maskable')} <= tamanos


def test_iconos_del_manifest_existen_con_su_tamano(client):
    for icono in client.get('/manifest.webmanifest').get_json()['icons']:
        resp = client.get(icono['src'])
        assert resp.status_code == 200, icono['src']
        rel = icono['src'].split('/static/', 1)[1].split('?', 1)[0]
        ancho, alto = _tamano_png(STATIC / rel)
        assert f'{ancho}x{alto}' == icono['sizes']


def test_apple_touch_icon_180(client):
    assert _tamano_png(STATIC / 'pwa' / 'apple-touch-icon.png') == (180, 180)


def test_manifest_usa_nombre_de_la_marca(app, client):
    from app.extensions import db
    from app.models.marca import get_marca
    cfg = get_marca()
    cfg.nombre = 'Folios Hospital Norte'
    db.session.commit()
    m = client.get('/manifest.webmanifest').get_json()
    assert m['name'] == 'Folios Hospital Norte'
    assert m['short_name'] == 'Folios'


def test_nombre_corto():
    assert nombre_corto('Folios') == 'Folios'
    assert nombre_corto('Gestión de Folios') == 'Gestión'
    assert len(nombre_corto('Supercalifragilístico total')) == MAX_NOMBRE_CORTO


def test_service_worker_en_la_raiz_sin_cache(client):
    resp = client.get('/sw.js')
    assert resp.status_code == 200
    assert resp.mimetype == 'application/javascript'
    assert resp.headers['Cache-Control'] == 'no-cache'
    assert resp.headers['Service-Worker-Allowed'] == '/'
    assert b"addEventListener('fetch'" in resp.data


def test_service_worker_no_guarda_html_ni_api():
    # Solo /static/ y la página offline: nunca páginas con datos o tokens CSRF.
    sw = (STATIC / 'pwa' / 'sw.js').read_text()
    assert "url.pathname.startsWith('/static/')" in sw
    assert "request.method !== 'GET'" in sw


def test_pagina_offline_precacheada_existe(client):
    assert client.get('/static/pwa/offline.html').status_code == 200


def test_login_enlaza_manifest_y_metadatos_ios(client):
    html = client.get('/auth/login').get_data(as_text=True)
    assert 'rel="manifest" href="/manifest.webmanifest"' in html
    assert 'rel="apple-touch-icon"' in html
    assert 'name="apple-mobile-web-app-capable" content="yes"' in html
    assert 'name="theme-color"' in html
    assert 'js/pwa.js' in html and 'data-sw="/sw.js"' in html
    assert 'data-pwa-instalar' in html


def test_navbar_tiene_boton_instalar_oculto(auth_client):
    html = auth_client.get('/dashboard/').get_data(as_text=True)
    i = html.index('data-pwa-instalar')
    boton = html[html.rindex('<button', 0, i):html.index('>', i)]
    assert 'd-none' in boton  # pwa.js lo muestra solo si se puede instalar


def test_manifest_y_sw_exentos_de_rate_limit(limiter_client):
    for ruta in ('/manifest.webmanifest', '/sw.js'):
        resp = limiter_client.get(ruta)
        assert resp.status_code == 200
        assert 'X-RateLimit-Limit' not in resp.headers, ruta
