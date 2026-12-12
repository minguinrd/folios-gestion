"""Catálogo de temas (paletas) de la app. Única fuente: módulo /temas, base.html y PWA.

Cada tema redefine las variables CSS de static/css/variables.css. Contrastes
mínimos (tests/test_temas.py): blanco sobre `primary` ≥ 4.5:1 (botones),
textos del menú sobre `sidebar_bg` ≥ 4.5:1 y `link_dark` sobre el fondo
oscuro ≥ 4.5:1.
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
}

_CAMPOS = ('nombre', 'descripcion', 'primary', 'primary_dark', 'primary_active', 'accent',
           'sidebar_bg', 'sidebar_text', 'sidebar_text_dim', 'link_dark')


def _rgb(hex_color):
    h = hex_color.lstrip('#')
    return ', '.join(str(int(h[i:i + 2], 16)) for i in (0, 2, 4))


TEMAS = {
    clave: {'clave': clave, **dict(zip(_CAMPOS, valores)), 'primary_rgb': _rgb(valores[2]),
            'primary_dark_rgb': _rgb(valores[3]), 'link_dark_rgb': _rgb(valores[9])}
    for clave, valores in _CATALOGO.items()
}


def tema(clave):
    """Tema de `clave`; una clave desconocida o vacía cae al tema por defecto."""
    return TEMAS.get(clave or '', TEMAS[TEMA_DEFECTO])
