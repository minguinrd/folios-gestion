"""Sincronización hacia Google Sheets (cuenta de servicio).

Dos pestañas en la misma hoja de cálculo:
  - GOOGLE_SHEET_WORKSHEET (default «folios»): todos los folios.
  - «BIRMM» (HOJA_BIRMM): solo los folios con datos BIRMM capturados (edad).

Estrategia en cada pestaña: upsert por fila con key = folio.id —
  1. actualizaciones (solo celdas que difieren, preserva formato manual),
  2. eliminación de filas huérfanas (key en el sheet y no en la DB),
  3. append de filas nuevas.
value_input_option='RAW' en todas las escrituras: un valor '=...' se guarda
como texto y nunca se evalúa como fórmula (equivalente a neutralizar_formulas).
"""

import logging
import os

from sqlalchemy import text as sa_text
from sqlalchemy.orm import selectinload

from app.extensions import db
from app.models.defuncion_dato import DefuncionDato
from app.models.entrega_folio import EntregaFolio
from app.models.folio import Folio
from app.models.devolucion_folio import DevolucionFolio
from app.models.memo import Memo

logger = logging.getLogger(__name__)

ENCABEZADOS = [
    'ID', 'Folio', 'Tipo Certificado', 'Año', 'Centro', 'Estado',
    'Digitado', 'Escaneado', 'Nulo',
    'Fecha Entrega', 'Entregado por', 'Fecha Devolución', 'Recibido Por',
    'Memo',  # al final: la app de Bioestadística lee las columnas por nombre
]

HOJA_BIRMM = 'BIRMM'
# Columnas del listado/exports de BIRMM (COLUMNAS_DEFUNCION) precedidas del id.
ENCABEZADOS_BIRMM = [
    'ID', 'Folio', 'Año', 'Tipo Certificado', 'Centro', 'Edad',
    'Pregunta 14', 'Pregunta 22', 'Capturado por', 'Actualizado',
]

LOCK_NAME = 'gsheet_sync'


class ErrorSincronizacion(Exception):
    """Error de sync con mensaje apto para el usuario (ya en español)."""


def _config(app_config):
    if app_config is None:
        from flask import current_app
        app_config = current_app.config
    return (
        app_config.get('GOOGLE_SERVICE_ACCOUNT_JSON', ''),
        app_config.get('GOOGLE_SHEET_ID', ''),
        app_config.get('GOOGLE_SHEET_WORKSHEET', 'folios'),
    )


def get_client(app_config=None):
    """Cliente gspread autenticado con la cuenta de servicio."""
    ruta, _, _ = _config(app_config)
    if not ruta:
        raise ErrorSincronizacion(
            'Falta la credencial de Google: configure GOOGLE_SERVICE_ACCOUNT_JSON.')
    if not os.path.isfile(ruta):
        raise ErrorSincronizacion(
            'No existe el archivo de credenciales de Google en la ruta configurada.')
    try:
        import gspread
        return gspread.service_account(filename=ruta)
    except ErrorSincronizacion:
        raise
    except Exception as exc:
        logger.exception('No se pudo autenticar con Google Sheets')
        raise ErrorSincronizacion(
            'No se pudo autenticar con Google Sheets. Verifique el archivo de credenciales.') from exc


def _eager(query):
    return query.options(
        selectinload(Folio.tipo_cert),
        selectinload(Folio.entrega).selectinload(EntregaFolio.centro),
        selectinload(Folio.entrega).selectinload(EntregaFolio.usuario),
        selectinload(Folio.devolucion).selectinload(DevolucionFolio.centro),
        selectinload(Folio.devolucion).selectinload(DevolucionFolio.usuario),
        selectinload(Folio.memo).selectinload(Memo.centro),
    )


def fila_folio(f):
    """Fila de 14 columnas: id + los mismos 12 campos/formato del Excel de
    reportes + Memo. Un reservado aún no tiene entrega: su Centro es el del memo."""
    entrega = f.entrega
    devolucion = f.devolucion
    memo = f.memo
    if entrega and entrega.centro:
        centro = entrega.centro.name
    elif f.estado == 'reservado' and memo:
        centro = memo.centro.name
    else:
        centro = ''
    if memo is None:
        texto_memo = ''
    elif f.estado == 'devuelto_vacio':
        texto_memo = f'{memo.numero} (devuelto en blanco)'
    else:
        texto_memo = memo.numero
    return [
        str(f.id),
        str(f.folio),
        f.tipo_cert.name if f.tipo_cert else '',
        str(f.anioCert),
        centro,
        f.estado,
        'Sí' if f.digitado else 'No',
        'Sí' if f.escaneado else 'No',
        'Sí' if f.nulo else 'No',
        entrega.fechaEntrega.strftime('%d/%m/%Y') if entrega and entrega.fechaEntrega else '-',
        entrega.usuario.username if entrega and entrega.usuario else '-',
        devolucion.fechaDevolucion.strftime('%d/%m/%Y') if devolucion and devolucion.fechaDevolucion else '-',
        devolucion.usuario.username if devolucion and devolucion.usuario else '-',
        texto_memo,
    ]


def _adquirir_lock():
    """GET_LOCK de MySQL serializa manual vs worker. Otras dialectos (SQLite en
    tests) no tienen el concepto: se salta."""
    if db.engine.dialect.name != 'mysql':
        return True
    fila = db.session.execute(
        sa_text('SELECT GET_LOCK(:nombre, 0)'), {'nombre': LOCK_NAME}
    ).scalar()
    return fila == 1


def _liberar_lock():
    if db.engine.dialect.name != 'mysql':
        return
    db.session.execute(sa_text('SELECT RELEASE_LOCK(:nombre)'), {'nombre': LOCK_NAME})


def fila_birmm(f):
    """Fila de ENCABEZADOS_BIRMM: id + los valores del Excel de BIRMM, como texto
    (get_all_values devuelve texto: así una fila sin cambios compara igual)."""
    from app.defunciones import fila_defuncion
    return [str(f.id)] + ['' if v is None else str(v) for v in fila_defuncion(f)]


def _folios_birmm():
    return Folio.query.join(DefuncionDato, DefuncionDato.folio_id == Folio.id) \
        .filter(DefuncionDato.edad.isnot(None)) \
        .options(
            selectinload(Folio.tipo_cert),
            selectinload(Folio.entrega).selectinload(EntregaFolio.centro),
            selectinload(Folio.defuncion).selectinload(DefuncionDato.usuario),
        ).order_by(Folio.folio, Folio.id).all()


def _abrir_hoja(gc, app_config=None):
    _, sheet_id, _ = _config(app_config)
    if not sheet_id:
        raise ErrorSincronizacion('Falta la hoja de cálculo: configure GOOGLE_SHEET_ID.')
    try:
        return gc.open_by_key(sheet_id)
    except Exception as exc:
        logger.exception('No se pudo abrir la hoja %s', sheet_id)
        raise ErrorSincronizacion(
            'No se pudo abrir la hoja. Verifique GOOGLE_SHEET_ID y que la hoja '
            'esté compartida con la cuenta de servicio como editor.') from exc


def _worksheet(sh, nombre, columnas):
    """Pestaña `nombre` de la hoja; la crea si no existe."""
    import gspread
    try:
        ws = sh.worksheet(nombre)
    except gspread.WorksheetNotFound:
        return sh.add_worksheet(title=nombre, rows=1000, cols=columnas)
    # Pestaña creada antes de sumar columnas (p. ej. Pregunta 22): ensancharla.
    if ws.col_count < columnas:
        ws.add_cols(columnas - ws.col_count)
    return ws


def _fila_vacia(row):
    return not row or not any(str(c).strip() for c in row)


def _letra_columna(n):
    """1 → A, 26 → Z, 27 → AA."""
    letras = ''
    while n:
        n, resto = divmod(n - 1, 26)
        letras = chr(65 + resto) + letras
    return letras


def _upsert(ws, encabezados, deseadas):
    """Deja `ws` con `encabezados` y una fila por elemento de `deseadas` (key =
    columna A). Devuelve {'agregadas', 'actualizadas', 'eliminadas', 'total'}."""
    valores = ws.get_all_values()
    if not valores or valores[0] != encabezados:
        ws.update([encabezados], 'A1', value_input_option='RAW')
        valores = valores or [encabezados]

    por_id_db = {row[0]: row for row in deseadas}

    # filas existentes: índice 1-based (row 1 = header) -> values
    existentes = {}
    for i, row in enumerate(valores[1:], start=2):
        if _fila_vacia(row):
            continue
        existentes[str(row[0])] = (i, row)

    # 1) actualizaciones: solo filas que difieren (posiciones actuales)
    ultima = _letra_columna(len(encabezados))
    actualizaciones = []
    for key, (indice, row) in existentes.items():
        deseada = por_id_db.get(key)
        if deseada is None:
            continue
        normalizada = list(row) + [''] * (len(encabezados) - len(row))
        if normalizada[:len(encabezados)] != deseada:
            actualizaciones.append({'range': f'A{indice}:{ultima}{indice}',
                                    'values': [deseada]})
    if actualizaciones:
        ws.batch_update(actualizaciones, value_input_option='RAW')

    # 2) huérfanas (key en sheet, no en DB): tramos contiguos, ejecutados
    # bottom-up para que borrar filas altas no desplace las bajas.
    indices_huerfanas = sorted(
        i for key, (i, _) in existentes.items() if key not in por_id_db
    )
    tramos = []
    for i in indices_huerfanas:
        if tramos and i == tramos[-1][-1] + 1:
            tramos[-1].append(i)
        else:
            tramos.append([i])
    eliminadas = 0
    for tramo in reversed(tramos):
        ws.delete_rows(tramo[0], tramo[-1])   # delete_rows(start, end) inclusivo
        eliminadas += len(tramo)

    # 3) nuevas: al final (el sheet puede reordenarse a mano; la DB manda el set)
    nuevas = [row for key, row in por_id_db.items() if key not in existentes]
    if nuevas:
        ws.append_rows(nuevas, value_input_option='RAW')

    return {
        'agregadas': len(nuevas),
        'actualizadas': len(actualizaciones),
        'eliminadas': eliminadas,
        'total': len(deseadas),
    }


def sincronizar(app_config=None):
    """Upsert completo de las dos pestañas. Devuelve los conteos de folios
    {'agregadas', 'actualizadas', 'eliminadas', 'total'} más 'birmm' con los
    mismos conteos de la pestaña BIRMM. Lanza ErrorSincronizacion con mensaje
    en español."""
    if not _adquirir_lock():
        raise ErrorSincronizacion('Sincronización ya en curso.')

    try:
        sh = _abrir_hoja(get_client(app_config), app_config)
        _, _, nombre = _config(app_config)

        folios = _eager(Folio.query).order_by(Folio.folio, Folio.id).all()
        counts = _upsert(_worksheet(sh, nombre, len(ENCABEZADOS)), ENCABEZADOS,
                         [fila_folio(f) for f in folios])
        counts['birmm'] = _upsert(
            _worksheet(sh, HOJA_BIRMM, len(ENCABEZADOS_BIRMM)), ENCABEZADOS_BIRMM,
            [fila_birmm(f) for f in _folios_birmm()])
        logger.info('Sync Google Sheets: %s', counts)
        return counts
    finally:
        _liberar_lock()
