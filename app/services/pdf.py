"""Encabezado compartido de los PDF exportados (WeasyPrint).

El logo va como data-URI: WeasyPrint lo incrusta sin acceder a la red ni al
sistema de archivos. Sin logo el encabezado queda solo con los textos.
"""

import logging
import os
from base64 import b64encode

from flask import current_app
from markupsafe import escape

from app.models.marca import DEPARTAMENTO_DEFECTO, INSTITUCION_DEFECTO, get_marca

logger = logging.getLogger(__name__)


def logo_pdf():
    """`<img>` centrado con el logo actual, o '' si no hay logo."""
    try:
        cfg = get_marca()
    except Exception:
        logger.warning('PDF sin logo: no se pudo leer la marca', exc_info=True)
        return ''
    if not cfg.logo:
        return ''
    b64 = b64encode(cfg.logo).decode('ascii')
    mime = cfg.logo_mime or 'image/png'
    return (
        f'<img src="data:{mime};base64,{b64}" alt="" '
        'style="display:block; height:48px; margin:0 auto 8px;">'
    )


def textos_institucionales():
    """(institución, departamento) ya escapados para HTML; defaults si la DB falla."""
    try:
        cfg = get_marca()
        institucion = (cfg.institucion or '').strip() or INSTITUCION_DEFECTO
        departamento = (cfg.departamento or '').strip() or DEPARTAMENTO_DEFECTO
    except Exception:
        logger.warning('PDF con textos por defecto: no se pudo leer la marca', exc_info=True)
        institucion, departamento = INSTITUCION_DEFECTO, DEPARTAMENTO_DEFECTO
    return escape(institucion), escape(departamento)


def encabezado_pdf(titulo):
    """Bloque `.header` completo: logo opcional + textos institucionales + h3."""
    institucion, departamento = textos_institucionales()
    return f'''
        <div class="header">
            {logo_pdf()}
            <h1>{institucion}</h1>
            <h2>{departamento}</h2>
            <h3>{titulo}</h3>
        </div>'''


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
    from markupsafe import Markup
    html = render_template(plantilla, encabezado=Markup(encabezado_pdf(escape(titulo))),
                           generado=datetime.now().strftime('%d/%m/%Y %H:%M'), **contexto)
    return pdf_bytes(html)


def imagen_pdf(nombre):
    """PNG de static/img como data-URI (WeasyPrint sin red ni disco)."""
    ruta = os.path.join(current_app.static_folder, 'img', nombre)
    with open(ruta, 'rb') as f:
        return 'data:image/png;base64,' + b64encode(f.read()).decode('ascii')
