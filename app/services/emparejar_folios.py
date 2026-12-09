"""Emparejar filas de un Excel de importación con folios de la base.

Un número de folio no es único (se repite entre año/tipo). Las columnas
opcionales `anio` y `tipo` (nombre del tipo de certificado) acotan la
búsqueda; una fila que aun así coincide con más de un folio es AMBIGUA y no
resuelve a ningún folio (antes se marcaban todas las coincidencias: un "1000"
anulaba el 1000 de todos los años y tipos).
"""

from app.models.folio import Folio
from app.models.tipo_certificado import TipoCertificado
from app.services import import_excel

ERROR_AMBIGUO = 'Ambiguo: indique año y tipo'
ERROR_REPETIDO = 'Repetido en el archivo'


def resolver_filas(filas, solo_tipos=None):
    """Filas (dicts con folio/anio/tipo) → lista de resultados, uno por fila.

    Cada resultado: {'n', 'folio', 'anio', 'tipo', 'fila', 'obj', 'error'}.
    `obj` es el Folio único cuando `error is None`; si no, None. Una sola
    consulta de folios para todo el archivo. `solo_tipos` (ids): en filas SIN
    columna tipo se prefieren coincidencias de esos tipos (un número repetido
    en un tipo ajeno no vuelve ambigua la fila); si no hay ninguna, cuentan
    todas. Una fila con tipo explícito no se acota.
    """
    tipos = {t.name.strip().lower(): t.id for t in TipoCertificado.query.all()}
    resultados = []
    pendientes = []
    vistos = set()

    for i, fila in enumerate(filas, 1):
        anio_raw, tipo_raw = fila.get('anio'), fila.get('tipo')
        tipo_txt = '' if tipo_raw is None else str(tipo_raw).strip()
        r = {'n': i, 'folio': fila.get('folio'), 'anio': anio_raw, 'tipo': tipo_txt,
             'fila': fila, 'obj': None, 'error': None}
        resultados.append(r)

        numero = import_excel.a_entero(fila.get('folio'))
        if numero is None or numero <= 0:
            r['error'] = 'Número inválido'
            continue
        r['folio'] = numero
        anio = None
        if anio_raw is not None and str(anio_raw).strip() != '':
            anio = import_excel.a_entero(anio_raw)
            if anio is None or anio < 1900 or anio > 9999:
                r['error'] = 'Año inválido'
                continue
        r['anio'] = anio
        tipo_id = None
        if tipo_txt:
            tipo_id = tipos.get(tipo_txt.lower())
            if tipo_id is None:
                r['error'] = 'Tipo desconocido'
                continue
        clave = (numero, anio, tipo_id)
        if clave in vistos:
            r['error'] = ERROR_REPETIDO
            continue
        vistos.add(clave)
        pendientes.append((r, anio, tipo_id))

    por_numero = {}
    numeros = {r['folio'] for r, _, _ in pendientes}
    if numeros:
        for folio in Folio.query.filter(Folio.folio.in_(numeros)).all():
            por_numero.setdefault(folio.folio, []).append(folio)

    ids_vistos = set()
    for r, anio, tipo_id in pendientes:
        coincidencias = [
            f for f in por_numero.get(r['folio'], [])
            if (anio is None or f.anioCert == anio)
            and (tipo_id is None or f.tipoCert_id == tipo_id)
        ]
        if tipo_id is None and solo_tipos is not None:
            preferidas = [f for f in coincidencias if f.tipoCert_id in solo_tipos]
            # Sin ninguna en los tipos preferidos se usan todas: el llamador
            # reporta el motivo real (p. ej. "Tipo sin captura").
            coincidencias = preferidas or coincidencias
        if not coincidencias:
            r['error'] = 'No existe'
        elif len(coincidencias) > 1:
            r['error'] = ERROR_AMBIGUO
        elif coincidencias[0].id in ids_vistos:
            r['error'] = ERROR_REPETIDO
        else:
            ids_vistos.add(coincidencias[0].id)
            r['obj'] = coincidencias[0]
        r['encontrados'] = len(coincidencias)
    return resultados
