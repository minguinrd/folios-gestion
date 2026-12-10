"""Reglas de captura de datos de defunción (edad y pregunta 14).

Única puerta de escritura de `defuncion_datos`: la pantalla de captura y la
importación pasan por `guardar`, que rechaza folios nulos y tipos sin
`captura_defuncion` (el JS solo avisa; el gate real es este).
"""

import unicodedata

from app.extensions import db
from app.models.defuncion_dato import EDAD_MAX, EDAD_MIN, DefuncionDato
from app.services.audit import log_audit

ERROR_NULO = 'Folio nulo: no admite datos de defunción.'
ERROR_TIPO = 'El tipo de certificado no admite datos de defunción.'
ERROR_AJENO = 'Folio capturado por otro usuario: solo un administrador puede modificarlo.'

_P14_SI = {'si', 's', '1', 'true'}
_P14_NO = {'no', 'n', '0', 'false'}


class CapturaError(ValueError):
    """El folio no admite datos de defunción (nulo o tipo sin captura)."""


def parsear_edad(valor):
    """Edad en años (int 0–130) desde int, float entero o texto; si no, ValueError."""
    if isinstance(valor, bool):
        raise ValueError('Edad inválida')
    if isinstance(valor, float):
        if not valor.is_integer():
            raise ValueError('Edad inválida')
        valor = int(valor)
    elif isinstance(valor, str):
        texto = valor.strip()
        if not texto.isdigit():
            raise ValueError('Edad inválida')
        valor = int(texto)
    if not isinstance(valor, int) or not EDAD_MIN <= valor <= EDAD_MAX:
        raise ValueError('Edad inválida')
    return valor


def _sin_acentos(texto):
    return ''.join(c for c in unicodedata.normalize('NFD', texto)
                   if unicodedata.category(c) != 'Mn')


def parsear_p14(valor):
    """Sí/No (sin importar mayúsculas ni acentos), 1/0, true/false → bool."""
    if isinstance(valor, bool):
        return valor
    if isinstance(valor, (int, float)) and valor in (0, 1):
        return bool(valor)
    if isinstance(valor, str):
        texto = _sin_acentos(valor.strip().lower())
        if texto in _P14_SI:
            return True
        if texto in _P14_NO:
            return False
    raise ValueError('Pregunta 14 inválida')


def validar_folio(folio):
    """CapturaError si el folio no admite datos (tipo primero, luego nulo)."""
    if not folio.tipo_cert or not folio.tipo_cert.captura_defuncion:
        raise CapturaError(ERROR_TIPO)
    if folio.nulo:
        raise CapturaError(ERROR_NULO)


def capturado_por_otro(folio, user_id):
    """True si el folio ya tiene datos y el último que los guardó es otro usuario."""
    dato = folio.defuncion
    return dato is not None and dato.edad is not None and dato.user_id != user_id


def validar_autoria(folio, user_id):
    """CapturaError si los datos del folio los capturó otro usuario."""
    if capturado_por_otro(folio, user_id):
        raise CapturaError(ERROR_AJENO)


def estado_cambio(folio, edad, p14):
    """'Nuevo' | 'Sobrescribe' | 'Sin cambios' respecto de lo guardado."""
    dato = folio.defuncion
    if dato is None or (dato.edad is None and dato.pregunta14 is None):
        return 'Nuevo'
    if dato.edad == edad and dato.pregunta14 == p14:
        return 'Sin cambios'
    return 'Sobrescribe'


def guardar(folio, edad, p14, user_id, solo_propios=False):
    """Crea/actualiza los datos del folio y audita. No hace commit.

    Devuelve 'INSERT' | 'UPDATE' | 'SIN_CAMBIOS' (este último no audita).
    `solo_propios` (no-admin): no toca datos que capturó otro usuario.
    """
    validar_folio(folio)
    if solo_propios:
        validar_autoria(folio, user_id)
    dato = folio.defuncion
    nuevos = {'folio_numero': folio.folio, 'edad': edad, 'pregunta14': p14}
    if dato is None:
        dato = DefuncionDato(folio_id=folio.id, edad=edad, pregunta14=p14, user_id=user_id)
        folio.defuncion = dato
        db.session.add(dato)
        db.session.flush()
        log_audit(user_id, 'INSERT', 'defuncion_datos', dato.id, None, nuevos)
        return 'INSERT'
    if dato.edad == edad and dato.pregunta14 == p14:
        return 'SIN_CAMBIOS'
    anteriores = {'folio_numero': folio.folio, 'edad': dato.edad,
                  'pregunta14': dato.pregunta14}
    dato.edad, dato.pregunta14, dato.user_id = edad, p14, user_id
    log_audit(user_id, 'UPDATE', 'defuncion_datos', dato.id, anteriores, nuevos)
    return 'UPDATE'
