"""App instalable (PWA): manifest y service worker en la raíz del sitio.

Ambas rutas son públicas (el login ya las necesita) y exentas de rate limit:
el navegador pide el manifest en cada carga y revisa el SW en cada navegación.

`/sw.js` se sirve desde la raíz y no desde /static/ porque el alcance de un
service worker es la carpeta de donde se sirve: desde /static/js/ solo
controlaría /static/js/*.
"""
import os

from flask import Blueprint, Response, current_app, jsonify, url_for

from app.extensions import limiter
from app.models.marca import marca_template_dict

pwa_bp = Blueprint('pwa', __name__)

COLOR_TEMA = '#1E40AF'  # --primary de static/css/variables.css
COLOR_FONDO = '#ffffff'
MAX_NOMBRE_CORTO = 12  # lo que cabe bajo un ícono en Android/iOS sin cortarse


def nombre_corto(nombre):
    nombre = (nombre or '').strip()
    if len(nombre) <= MAX_NOMBRE_CORTO:
        return nombre
    primera = nombre.split()[0]
    return primera if len(primera) <= MAX_NOMBRE_CORTO else nombre[:MAX_NOMBRE_CORTO]


@pwa_bp.route('/manifest.webmanifest')
@limiter.exempt
def manifest():
    marca = marca_template_dict()
    datos = {
        'id': '/',
        'name': marca['nombre'],
        'short_name': nombre_corto(marca['nombre']),
        'description': marca['institucion'],
        'lang': 'es',
        'dir': 'ltr',
        'start_url': url_for('main.index'),
        'scope': '/',
        'display': 'standalone',
        'orientation': 'any',
        'theme_color': COLOR_TEMA,
        'background_color': COLOR_FONDO,
        'icons': [
            {'src': url_for('static', filename='pwa/icon-192.png'),
             'sizes': '192x192', 'type': 'image/png', 'purpose': 'any'},
            {'src': url_for('static', filename='pwa/icon-512.png'),
             'sizes': '512x512', 'type': 'image/png', 'purpose': 'any'},
            {'src': url_for('static', filename='pwa/icon-maskable-512.png'),
             'sizes': '512x512', 'type': 'image/png', 'purpose': 'maskable'},
        ],
    }
    respuesta = jsonify(datos)
    respuesta.mimetype = 'application/manifest+json'
    # El nombre sale de la marca (editable): que un cambio llegue pronto.
    respuesta.headers['Cache-Control'] = 'no-cache'
    return respuesta


@pwa_bp.route('/sw.js')
@limiter.exempt
def service_worker():
    ruta = os.path.join(current_app.static_folder, 'pwa', 'sw.js')
    with open(ruta, 'rb') as f:
        contenido = f.read()
    return Response(contenido, mimetype='application/javascript', headers={
        # Sin caché HTTP: el navegador debe ver un sw.js nuevo tras desplegar.
        'Cache-Control': 'no-cache',
        'Service-Worker-Allowed': '/',
    })
