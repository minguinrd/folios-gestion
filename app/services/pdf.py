"""Encabezado compartido de los PDF exportados (WeasyPrint).

El logo va como data-URI: WeasyPrint lo incrusta sin acceder a la red ni al
sistema de archivos. Sin logo el encabezado queda solo con los textos.
"""

import logging
import os
from base64 import b64encode
from functools import lru_cache

from flask import current_app
from markupsafe import Markup, escape

from app.models.marca import DEPARTAMENTO_DEFECTO, INSTITUCION_DEFECTO, get_marca

logger = logging.getLogger(__name__)


def logo_marca():
    """(bytes, mime) del logo actual; (None, None) si no hay o la DB falla."""
    try:
        cfg = get_marca()
    except Exception:
        logger.warning('Exportación sin logo: no se pudo leer la marca', exc_info=True)
        return None, None
    return (cfg.logo, cfg.logo_mime or 'image/png') if cfg.logo else (None, None)


def logo_pdf():
    """`<img>` con el logo actual, o '' si no hay logo."""
    logo, mime = logo_marca()
    if not logo:
        return ''
    b64 = b64encode(logo).decode('ascii')
    return (
        f'<img src="data:{mime};base64,{b64}" alt="" '
        'style="display:block;">'
    )


def textos_institucionales():
    """(institución, departamento) sin escapar; defaults si la DB falla."""
    try:
        cfg = get_marca()
        institucion = (cfg.institucion or '').strip() or INSTITUCION_DEFECTO
        departamento = (cfg.departamento or '').strip() or DEPARTAMENTO_DEFECTO
    except Exception:
        logger.warning('Exportación con textos por defecto: no se pudo leer la marca', exc_info=True)
        institucion, departamento = INSTITUCION_DEFECTO, DEPARTAMENTO_DEFECTO
    return institucion, departamento


def encabezado_pdf(titulo):
    """Membrete `.header`: logo opcional e institución a la izquierda, título a la derecha."""
    institucion, departamento = map(escape, textos_institucionales())
    return f'''
        <div class="header">
            {logo_pdf()}
            <div class="institucion"><h1>{institucion}</h1><h2>{departamento}</h2></div>
            <div class="documento"><h3>{titulo}</h3></div>
        </div>'''


# Fira Sans (latin) 400 y 600, la letra de la app: ver static/vendor/fira/css/fonts.css.
_FUENTES_PDF = {400: 'FiraSans-c649595286-latin.woff2', 600: 'FiraSans-2be424eb02-latin.woff2'}


@lru_cache(maxsize=1)
def fuentes_pdf():
    """`@font-face` en data-URI: la imagen Docker solo trae DejaVu, y los PDF
    deben salir iguales en cualquier servidor."""
    reglas = []
    for peso, archivo in _FUENTES_PDF.items():
        ruta = os.path.join(current_app.static_folder, 'vendor', 'fira', 'fonts', archivo)
        with open(ruta, 'rb') as f:
            b64 = b64encode(f.read()).decode('ascii')
        reglas.append(f"@font-face {{ font-family: 'Fira Sans'; font-weight: {peso}; "
                      f"src: url(data:font/woff2;base64,{b64}) format('woff2'); }}")
    return Markup('\n'.join(reglas))


def pdf_bytes(html):
    """PDF de `html` con WeasyPrint, que solo resuelve recursos `data:`.

    Por defecto WeasyPrint descarga cualquier URL del HTML (`file://`,
    `http://`): un valor sin escapar podría incrustar archivos del servidor o
    pedir URLs internas. Las imágenes de los PDF ya van como data-URI.
    Import diferido: sin pango (venv local) la importación da OSError.
    """
    import weasyprint
    from weasyprint.urls import URLFetcher
    fetcher = URLFetcher(allowed_protocols={'data'})
    return weasyprint.HTML(string=html, url_fetcher=fetcher).write_pdf()


def pdf_de_plantilla(plantilla, titulo, **contexto):
    """PDF de un template que extiende `pdf/base.html`, con el encabezado
    institucional y `titulo` (autoescapado: puede traer el nombre de un centro)."""
    from datetime import datetime

    from flask import render_template
    html = render_template(plantilla, titulo=titulo, fuentes=fuentes_pdf(), encabezado=Markup(encabezado_pdf(escape(titulo))),
                           generado=datetime.now().strftime('%d/%m/%Y %H:%M'), **contexto)
    return pdf_bytes(html)


def imagen_pdf(nombre):
    """PNG de static/img como data-URI (WeasyPrint sin red ni disco)."""
    ruta = os.path.join(current_app.static_folder, 'img', nombre)
    with open(ruta, 'rb') as f:
        return 'data:image/png;base64,' + b64encode(f.read()).decode('ascii')
