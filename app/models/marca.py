"""Marca visible de la aplicación (nombre, subtítulo, institución, logo y favicon)."""

import logging

from sqlalchemy.dialects import mysql

from app.extensions import db
from app.utils import utcnow

logger = logging.getLogger(__name__)

NOMBRE_DEFECTO = 'Gestión de Folios'
SUFIJO_DEFECTO = 'D1 Santiago'
SUBTITULO_DEFECTO = 'Bioestadística D1'
# Textos institucionales: barra superior, login/registro y encabezado de PDF.
# Vacío = estos valores (nunca se muestran en blanco).
INSTITUCION_DEFECTO = 'Dirección Provincial de Salud Santiago 1'
DEPARTAMENTO_DEFECTO = 'Departamento de Bioestadística'
# Abreviatura de la institución: prefijo del número de memorándum (PREFIJO-AAAA-NNNN).
MEMO_PREFIJO_DEFECTO = 'DPSS1'
MEMO_PREFIJO_MAX = 12

NOMBRE_MAX = 50
SUFIJO_MAX = 50
SUBTITULO_MAX = 80
INSTITUCION_MAX = 120
DEPARTAMENTO_MAX = 120
IMAGEN_MAX_BYTES = 512 * 1024  # 512 KB por imagen

# Extensión del archivo → MIME con el que se sirve la imagen.
# Sin SVG: los bytes se guardan tal cual y se sirven inline → un <script>
# en el SVG ejecuta en la app (XSS same-origin en /marca/logo).
MIME_POR_EXTENSION = {
    'png': 'image/png',
    'jpg': 'image/jpeg',
    'jpeg': 'image/jpeg',
    'webp': 'image/webp',
}
EXTENSIONES_PERMITIDAS = tuple(MIME_POR_EXTENSION)

# BLOB no alcanza para 512 KB (64 KB); en MySQL hace falta LONGBLOB.
_IMAGEN = db.LargeBinary().with_variant(mysql.LONGBLOB(), 'mysql')


class MarcaConfig(db.Model):
    """Fila singleton (id=1) con la marca de la aplicación.

    Logo y favicon se guardan como BLOB: sobreviven a rebuilds de la imagen
    Docker y no requieren volumen. Los textos vacíos caen al default.
    """

    __tablename__ = 'marca_config'

    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(NOMBRE_MAX), nullable=False, default=NOMBRE_DEFECTO)
    titulo_sufijo = db.Column(db.String(SUFIJO_MAX), default=SUFIJO_DEFECTO)
    subtitulo = db.Column(db.String(SUBTITULO_MAX), default=SUBTITULO_DEFECTO)
    institucion = db.Column(db.String(INSTITUCION_MAX))
    departamento = db.Column(db.String(DEPARTAMENTO_MAX))
    memo_prefijo = db.Column(db.String(MEMO_PREFIJO_MAX))  # NULL = MEMO_PREFIJO_DEFECTO
    logo = db.Column(_IMAGEN)
    logo_mime = db.Column(db.String(50))
    favicon = db.Column(_IMAGEN)
    favicon_mime = db.Column(db.String(50))
    # Clave de app/services/temas.py; NULL o desconocida = tema por defecto.
    tema = db.Column(db.String(30))
    # Claves de FUENTES / TAMANOS (app/services/temas.py); NULL = por defecto.
    fuente = db.Column(db.String(30))
    tamano_fuente = db.Column(db.String(10))
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)

    def __repr__(self):
        return f'<MarcaConfig {self.nombre!r} logo={bool(self.logo)}>'


def get_marca():
    """Devuelve la fila singleton, creándola con valores por defecto si falta."""
    cfg = db.session.get(MarcaConfig, 1)
    if cfg is None:
        cfg = MarcaConfig(id=1)
        db.session.add(cfg)
        db.session.commit()
    return cfg


def marca_template_dict():
    """Dict inyectado a los templates como `marca`.

    - Cache por request en flask.g (lo consumen base/sidebar/login/error pages).
    - Si la DB falla, devuelve los defaults: las páginas de error deben poder
      renderizarse aunque la DB esté caída.
    - Sin request context (tests de unit) no arma URLs ni cachea.
    """
    from flask import g, has_request_context, url_for

    from app.services.temas import fuente, tamano, tema

    en_request = has_request_context()
    if en_request:
        cache = getattr(g, 'marca_cache', None)
        if cache is not None:
            return cache

    defecto = {
        'nombre': NOMBRE_DEFECTO,
        'sufijo': SUFIJO_DEFECTO,
        'subtitulo': SUBTITULO_DEFECTO,
        'institucion': INSTITUCION_DEFECTO,
        'departamento': DEPARTAMENTO_DEFECTO,
        'tiene_logo': False,
        'tiene_favicon': False,
        'logo_mime': None,
        'favicon_mime': None,
        'logo_url': None,
        'favicon_url': None,
        'tema': tema(None),
        'fuente': fuente(None),
        'tamano': tamano(None),
    }
    try:
        cfg = get_marca()
        data = {
            'nombre': (cfg.nombre or '').strip() or NOMBRE_DEFECTO,
            'sufijo': (cfg.titulo_sufijo or '').strip(),
            'subtitulo': (cfg.subtitulo or '').strip(),
            'institucion': (cfg.institucion or '').strip() or INSTITUCION_DEFECTO,
            'departamento': (cfg.departamento or '').strip() or DEPARTAMENTO_DEFECTO,
            'tiene_logo': bool(cfg.logo),
            'tiene_favicon': bool(cfg.favicon),
            'logo_mime': cfg.logo_mime,
            'favicon_mime': cfg.favicon_mime,
            'logo_url': None,
            'favicon_url': None,
            'tema': tema(cfg.tema),
            'fuente': fuente(cfg.fuente),
            'tamano': tamano(cfg.tamano_fuente),
        }
        if en_request:
            if data['tiene_logo']:
                data['logo_url'] = url_for('marca.logo')
            if data['tiene_favicon']:
                data['favicon_url'] = url_for('marca.favicon')
    except Exception:
        # Respaldo a propósito: las páginas de error deben renderizar sin DB.
        logger.warning('Marca por defecto: no se pudo leer marca_config', exc_info=True)
        data = defecto

    if en_request:
        g.marca_cache = data
    return data
