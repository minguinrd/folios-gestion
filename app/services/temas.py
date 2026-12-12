"""Catálogo de temas (paletas) y fuentes de la app. Única fuente: módulo /temas, base.html y PWA.

Cada tema redefine las variables CSS de static/css/variables.css. El modo
oscuro no usa un gris fijo: sus fondos se derivan del tema (`_oscuros`), así
un tema verde es verde también en oscuro. Contrastes mínimos verificados en
tests/test_temas.py (AA, 4.5:1) en claro y en oscuro.
"""

TEMA_DEFECTO = 'institucional'

# clave: (nombre, descripción, primary, primary_dark, primary_active, accent,
#         sidebar_bg, sidebar_text, sidebar_text_dim, link_dark)
_CATALOGO = {
    'institucional': ('Azul institucional', 'El tema original: azul sobrio con menú pizarra.',
                      '#1E40AF', '#17358A', '#162F73', '#F59E0B',
                      '#1E293B', '#CBD5E1', '#94A3B8', '#93C5FD'),
    'corporativo': ('Azul corporativo', 'Azul intenso con menú carbón, típico de suites empresariales.',
                    '#0F62FE', '#0043CE', '#002D9C', '#F1C21B',
                    '#161616', '#C6C6C6', '#A8A8A8', '#78A9FF'),
    'oceano': ('Océano', 'Azul cielo profundo, limpio y luminoso.',
               '#0369A1', '#075985', '#0C4A6E', '#F59E0B',
               '#082F49', '#BAE6FD', '#7DD3FC', '#7DD3FC'),
    'indigo': ('Índigo', 'Índigo moderno, común en paneles SaaS.',
               '#4338CA', '#3730A3', '#312E81', '#F59E0B',
               '#1E1B4B', '#C7D2FE', '#A5B4FC', '#A5B4FC'),
    'verde_salud': ('Verde salud', 'Verde esmeralda asociado al sector salud.',
                    '#047857', '#065F46', '#064E3B', '#F59E0B',
                    '#022C22', '#A7F3D0', '#6EE7B7', '#6EE7B7'),
    'turquesa': ('Turquesa', 'Verde azulado sereno, habitual en apps clínicas.',
                 '#0F766E', '#115E59', '#134E4A', '#F97316',
                 '#042F2E', '#99F6E4', '#5EEAD4', '#5EEAD4'),
    'grafito': ('Grafito', 'Gris pizarra neutro, sin color de marca.',
                '#334155', '#1E293B', '#0F172A', '#0EA5E9',
                '#0F172A', '#CBD5E1', '#94A3B8', '#CBD5E1'),
    'purpura': ('Púrpura', 'Violeta profundo, elegante y distintivo.',
                '#6D28D9', '#5B21B6', '#4C1D95', '#F59E0B',
                '#2E1065', '#DDD6FE', '#C4B5FD', '#C4B5FD'),
    'borgona': ('Borgoña', 'Rojo vino formal, frecuente en entornos legales y financieros.',
                '#9F1239', '#881337', '#4C0519', '#F59E0B',
                '#4C0519', '#FECDD3', '#FDA4AF', '#FDA4AF'),
    'terracota': ('Terracota', 'Naranja tostado cálido con menú piedra.',
                  '#C2410C', '#9A3412', '#7C2D12', '#0EA5E9',
                  '#292524', '#E7E5E4', '#A8A29E', '#FDBA74'),
    # Modernos
    'medianoche': ('Medianoche', 'Azul eléctrico sobre marino casi negro, con acento cian.',
                   '#3B5BDB', '#2F4AC0', '#263D9E', '#22D3EE',
                   '#0B1026', '#C5CEEA', '#94A0C8', '#A5B4FC'),
    'nordico': ('Nórdico', 'Azul acero y grises fríos, minimalista y de bajo contraste visual.',
                '#4C6A92', '#3E5878', '#324863', '#EBCB8B',
                '#2E3440', '#D8DEE9', '#A3ABB9', '#88C0D0'),
    'cian': ('Cian', 'Cian profundo y fresco, propio de apps tecnológicas.',
             '#0E7490', '#155E75', '#164E63', '#F59E0B',
             '#083344', '#A5F3FC', '#67E8F9', '#67E8F9'),
    'rosa': ('Rosa', 'Rosa intenso contemporáneo con menú granate.',
             '#BE185D', '#9D174D', '#831843', '#14B8A6',
             '#500724', '#FBCFE8', '#F9A8D4', '#F9A8D4'),
    'fucsia': ('Fucsia', 'Magenta vibrante, de estética creativa y moderna.',
               '#A21CAF', '#86198F', '#701A75', '#22D3EE',
               '#4A044E', '#F5D0FE', '#F0ABFC', '#F0ABFC'),
    'ambar': ('Ámbar', 'Dorado tostado cálido con menú café.',
              '#B45309', '#92400E', '#78350F', '#0EA5E9',
              '#451A03', '#FDE68A', '#FCD34D', '#FCD34D'),
}

_CAMPOS = ('nombre', 'descripcion', 'primary', 'primary_dark', 'primary_active', 'accent',
           'sidebar_bg', 'sidebar_text', 'sidebar_text_dim', 'link_dark')


def _rgb(hex_color):
    h = hex_color.lstrip('#')
    return ', '.join(str(int(h[i:i + 2], 16)) for i in (0, 2, 4))


def _mezcla(color, base, proporcion):
    """`proporcion` de `color` sobre `base` (0 = base, 1 = color), en hex."""
    a = [int(color.lstrip('#')[i:i + 2], 16) for i in (0, 2, 4)]
    b = [int(base.lstrip('#')[i:i + 2], 16) for i in (0, 2, 4)]
    return '#' + ''.join(f'{round(y + (x - y) * proporcion):02X}' for x, y in zip(a, b))


def _oscuros(primary, sidebar_bg):
    """Superficies del modo oscuro teñidas con el tema (casi negro + un toque de color).

    Fondo < superficie (cards, tablas, diálogos) < borde, como el oscuro
    original (#0F172A / #16223A / #1E293B); el menú es su propio color oscurecido.
    """
    return {
        'dark_bg': _mezcla(primary, '#0B0D10', 0.10),
        'dark_surface': _mezcla(primary, '#13161B', 0.16),
        'dark_border': _mezcla(primary, '#1E2229', 0.24),
        'dark_sidebar': _mezcla(sidebar_bg, '#050608', 0.55),
    }


def _armar(clave, valores):
    t = {'clave': clave, **dict(zip(_CAMPOS, valores))}
    t.update(primary_rgb=_rgb(t['primary']), primary_dark_rgb=_rgb(t['primary_dark']),
             link_dark_rgb=_rgb(t['link_dark']), **_oscuros(t['primary'], t['sidebar_bg']))
    return t


TEMAS = {clave: _armar(clave, valores) for clave, valores in _CATALOGO.items()}


def tema(clave):
    """Tema de `clave`; una clave desconocida o vacía cae al tema por defecto."""
    return TEMAS.get(clave or '', TEMAS[TEMA_DEFECTO])


# ---------------------------------------------------------------- Fuentes
# Familias servidas desde static/vendor (sin CDN; ver vendor/README.md). Fira
# Sans ya la carga base.html siempre (también trae Fira Code), por eso no
# tiene css propio.

FUENTE_DEFECTO = 'fira'

# clave: (nombre, descripción, css en static/ o None)
_FUENTES = {
    'fira': ('Fira Sans', 'La fuente original: humanista y clara.', None),
    'inter': ('Inter', 'Diseñada para pantallas; muy legible en tablas y números.',
              'vendor/fuentes/inter/css/fonts.css'),
    'roboto': ('Roboto', 'La fuente de Android: neutra y compacta.',
               'vendor/fuentes/roboto/css/fonts.css'),
    'open_sans': ('Open Sans', 'Amplia y amigable, común en sitios institucionales.',
                  'vendor/fuentes/open_sans/css/fonts.css'),
    'source_sans_3': ('Source Sans 3', 'Sobria y cómoda para textos largos.',
                      'vendor/fuentes/source_sans_3/css/fonts.css'),
    'nunito_sans': ('Nunito Sans', 'Redondeada y moderna.',
                    'vendor/fuentes/nunito_sans/css/fonts.css'),
}

FUENTES = {clave: {'clave': clave, 'nombre': n, 'descripcion': d, 'css': css,
                   'familia': f"'{n}', 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif"}
           for clave, (n, d, css) in _FUENTES.items()}

TAMANO_DEFECTO = 'normal'

# clave: (nombre, descripción, px del texto base). Escala el `rem` de toda la app.
_TAMANOS = {
    'pequeno': ('Pequeño', 'Más datos en pantalla.', 15),
    'normal': ('Normal', 'El tamaño original.', 16),
    'grande': ('Grande', 'Más fácil de leer.', 18),
}

TAMANOS = {clave: {'clave': clave, 'nombre': n, 'descripcion': d, 'px': px,
                   'escala': f'{px / 16 * 100:g}%'}
           for clave, (n, d, px) in _TAMANOS.items()}


def fuente(clave):
    """Fuente de `clave`; desconocida o vacía = la fuente por defecto."""
    return FUENTES.get(clave or '', FUENTES[FUENTE_DEFECTO])


def tamano(clave):
    """Tamaño de texto de `clave`; desconocido o vacío = normal."""
    return TAMANOS.get(clave or '', TAMANOS[TAMANO_DEFECTO])
