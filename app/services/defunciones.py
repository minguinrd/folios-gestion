"""Reglas de captura de datos de defunción (edad, pregunta 14 y pregunta 22).

Única puerta de escritura de `defuncion_datos`: la pantalla de captura y la
importación pasan por `guardar`, que rechaza folios nulos y tipos sin
`captura_defuncion` (el JS solo avisa; el gate real es este).
"""

import re
import unicodedata

from app.extensions import db
from app.models.defuncion_dato import (EDAD_CAPTURA_MAX, EDAD_CAPTURA_MIN, P14_OPCIONES,
                                       P22_OPCIONES, DefuncionDato)
from app.services.audit import log_audit

ERROR_NULO = 'Folio nulo: no admite datos de defunción.'
ERROR_TIPO = 'El tipo de certificado no admite datos de defunción.'
ERROR_EDAD = f'Edad inválida: debe estar entre {EDAD_CAPTURA_MIN} y {EDAD_CAPTURA_MAX} años.'
ERROR_AJENO = 'Folio capturado por otro usuario: solo un administrador puede modificarlo.'



class CapturaError(ValueError):
    """El folio no admite datos de defunción (nulo o tipo sin captura)."""


def parsear_edad(valor):
    """Edad en años (int 10–49) desde int, float entero o texto; si no, ValueError."""
    if isinstance(valor, bool):
        raise ValueError(ERROR_EDAD)
    if isinstance(valor, float):
        if not valor.is_integer():
            raise ValueError(ERROR_EDAD)
        valor = int(valor)
    elif isinstance(valor, str):
        texto = valor.strip()
        if not texto.isdigit():
            raise ValueError(ERROR_EDAD)
        valor = int(texto)
    if not isinstance(valor, int) or not EDAD_CAPTURA_MIN <= valor <= EDAD_CAPTURA_MAX:
        raise ValueError(ERROR_EDAD)
    return valor


def _sin_acentos(texto):
    return ''.join(c for c in unicodedata.normalize('NFD', texto)
                   if unicodedata.category(c) != 'Mn')


def _normalizar(texto):
    texto = _sin_acentos(texto.strip().lower()).rstrip('.')
    return re.sub(r'\s+', ' ', texto)


def _parsear_opcion(valor, opciones, nombre):
    """Código (int o texto) o el texto de la opción (sin importar mayúsculas,
    acentos ni un prefijo «3.») → código int. Si no, ValueError."""
    error = ValueError(f'{nombre} inválida')
    if isinstance(valor, bool):
        raise error
    if isinstance(valor, float) and valor.is_integer():
        valor = int(valor)
    if isinstance(valor, int):
        if valor in opciones:
            return valor
        raise error
    if isinstance(valor, str):
        texto = _normalizar(valor)
        if texto.isdigit() and int(texto) in opciones:
            return int(texto)
        sin_prefijo = re.sub(r'^\d+\s*[.)-]\s*', '', texto)
        por_texto = {_normalizar(t): c for c, t in opciones.items()}
        if sin_prefijo in por_texto:
            return por_texto[sin_prefijo]
    raise error


def parsear_p14(valor):
    """Pregunta 14: código 1–7 o texto de la opción → código int."""
    return _parsear_opcion(valor, P14_OPCIONES, 'Pregunta 14')


def parsear_p22(valor):
    """Pregunta 22: código 1–9 o texto de la opción → código int."""
    return _parsear_opcion(valor, P22_OPCIONES, 'Pregunta 22')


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


def estado_cambio(folio, edad, p14, p22):
    """'Nuevo' | 'Sobrescribe' | 'Sin cambios' respecto de lo guardado."""
    dato = folio.defuncion
    if dato is None or (dato.edad is None and dato.pregunta14 is None):
        return 'Nuevo'
    if (dato.edad, dato.pregunta14, dato.pregunta22) == (edad, p14, p22):
        return 'Sin cambios'
    return 'Sobrescribe'


def _valores(folio, dato):
    return {'folio_numero': folio.folio, 'edad': dato.edad,
            'pregunta14': dato.pregunta14, 'pregunta22': dato.pregunta22}


def guardar(folio, edad, p14, p22, user_id, solo_propios=False):
    """Crea/actualiza los datos del folio y audita. No hace commit.

    Devuelve 'INSERT' | 'UPDATE' | 'SIN_CAMBIOS' (este último no audita).
    `solo_propios` (no-admin): no toca datos que capturó otro usuario.
    """
    validar_folio(folio)
    if solo_propios:
        validar_autoria(folio, user_id)
    dato = folio.defuncion
    nuevos = {'folio_numero': folio.folio, 'edad': edad, 'pregunta14': p14, 'pregunta22': p22}
    if dato is None:
        dato = DefuncionDato(folio_id=folio.id, edad=edad, pregunta14=p14, pregunta22=p22,
                             user_id=user_id)
        folio.defuncion = dato
        db.session.add(dato)
        db.session.flush()
        log_audit(user_id, 'INSERT', 'defuncion_datos', dato.id, None, nuevos)
        return 'INSERT'
    if (dato.edad, dato.pregunta14, dato.pregunta22) == (edad, p14, p22):
        return 'SIN_CAMBIOS'
    anteriores = _valores(folio, dato)
    dato.edad, dato.pregunta14, dato.pregunta22, dato.user_id = edad, p14, p22, user_id
    log_audit(user_id, 'UPDATE', 'defuncion_datos', dato.id, anteriores, nuevos)
    return 'UPDATE'


def eliminar(folio, user_id):
    """Borra los datos BIRMM del folio y audita. No hace commit. Solo admin
    (lo exige la ruta); el folio vuelve a quedar pendiente de captura."""
    dato = folio.defuncion
    log_audit(user_id, 'DELETE', 'defuncion_datos', dato.id, _valores(folio, dato), None)
    db.session.delete(dato)
