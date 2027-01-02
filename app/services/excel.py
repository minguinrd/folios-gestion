"""Exportación Excel con el mismo diseño que los PDF (templates/pdf/)."""

import logging
from datetime import datetime
from io import BytesIO
from itertools import chain, islice

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.drawing.image import Image
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet
from PIL import Image as ImagenPIL

from app.services.pdf import logo_marca, textos_institucionales
from app.utils import descarga

logger = logging.getLogger(__name__)

MIME_XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
# Con membrete, los encabezados de la tabla van en esta fila. Las plantillas de
# importación no lo llevan: import_excel.leer_filas los exige en la fila 1.
FILA_ENCABEZADO = 6

AZUL = '17365D'
_LINEA_AZUL = Side(style='medium', color=AZUL)
_IZQUIERDA = Alignment(horizontal='left')
_ENCABEZADO = {
    'font': Font(bold=True, color=AZUL),
    'border': Border(top=_LINEA_AZUL, bottom=_LINEA_AZUL),
    'alignment': Alignment(horizontal='left', vertical='center'),
}
_RAYA = Border(bottom=Side(style='thin', color='CBD5E1'))
_BANDA = PatternFill(bgColor='F4F7FB')

# La hoja se escribe en streaming: el ancho sale de las primeras filas.
FILAS_MUESTRA = 1000
ANCHO_MIN, ANCHO_MAX = 8, 60
ANCHO_CON_LOGO = 14
LOGO_PX = (95, 62)


def descarga_hojas(nombre, *hojas):
    """Response .xlsx con una hoja por cada (hoja, encabezados, filas[, título]).

    Con título lleva el membrete institucional. write_only: openpyxl no guarda
    el árbol de celdas en memoria (50k filas × 14 columnas pesan cientos de MB).
    """
    wb = Workbook(write_only=True)
    for hoja in hojas:
        _escribir_hoja(wb, *hoja)
    salida = BytesIO()
    wb.save(salida)
    return descarga(salida.getvalue(), MIME_XLSX, nombre)


def _escribir_hoja(wb, hoja, encabezados, filas, titulo=None):
    ws = wb.create_sheet(hoja)
    filas = iter(filas)
    muestra = list(islice(filas, FILAS_MUESTRA))
    logo = _logo() if titulo else None
    fila_enc = FILA_ENCABEZADO if titulo else 1
    ultima_col = get_column_letter(len(encabezados))

    # Anchos, paneles y ajuste de página van antes de la primera fila.
    for i, columna in enumerate(zip(encabezados, *muestra), 1):
        ancho = max(len(str('' if v is None else v)) for v in columna) + 3
        minimo = ANCHO_CON_LOGO if logo and i == 1 else ANCHO_MIN
        ws.column_dimensions[get_column_letter(i)].width = min(max(ancho, minimo), ANCHO_MAX)
    ws.freeze_panes = f'A{fila_enc + 1}'
    ws.sheet_properties.pageSetUpPr.fitToPage = True

    if titulo:
        _membrete(ws, titulo, logo)
    ws.row_dimensions[fila_enc].height = 20
    ws.append([celda_segura(ws, c, **_ENCABEZADO) for c in encabezados])
    ultima = fila_enc
    for ultima, fila in enumerate(chain(muestra, filas), fila_enc + 1):
        ws.append([celda_segura(ws, v, alignment=_IZQUIERDA) if isinstance(v, int)
                   else celda_segura(ws, v) for v in fila])

    if titulo:
        # Rayas y bandas como formato condicional: no cuestan nada por celda y
        # siguen alternadas después de ordenar la tabla.
        if ultima > fila_enc:
            rango = f'A{fila_enc + 1}:{ultima_col}{ultima}'
            ws.conditional_formatting.add(
                rango, FormulaRule(formula=['MOD(ROW(),2)=0'], fill=_BANDA, border=_RAYA))
            ws.conditional_formatting.add(rango, FormulaRule(formula=['TRUE'], border=_RAYA))
        ws.auto_filter.ref = f'A{fila_enc}:{ultima_col}{ultima}'
        _pagina(ws, titulo, len(encabezados), fila_enc)


def _membrete(ws, titulo, logo):
    """Filas 1 a 5: logo opcional, institución, departamento, título y fecha."""
    institucion, departamento = textos_institucionales()
    ws.sheet_view.showGridLines = False
    margen = []
    if logo:
        ws.add_image(logo, 'A1')
        margen = [None]  # el texto empieza en B, a la derecha del logo
    for n, (alto, texto, fuente) in enumerate((
            (20, institucion, Font(bold=True, size=14, color=AZUL)),
            (15, departamento, Font(size=10, color='475569')),
            (19, titulo, Font(bold=True, size=12)),
            (15, f'Generado: {datetime.now():%d/%m/%Y %H:%M}', Font(size=9, color='64748B'))), 1):
        ws.row_dimensions[n].height = alto
        ws.append([*margen, celda_segura(ws, texto, font=fuente)])
    ws.row_dimensions[FILA_ENCABEZADO - 1].height = 6
    ws.append([])


def _pagina(ws, titulo, n_columnas, fila_enc):
    """Carta ajustada al ancho, encabezado repetido y pie numerado, como el PDF."""
    ws.page_setup.paperSize = Worksheet.PAPERSIZE_LETTER
    ws.page_setup.orientation = 'landscape' if n_columnas > 8 else 'portrait'
    ws.page_setup.fitToHeight = 0
    for lado, cm in (('left', 1.2), ('right', 1.2), ('top', 1.1), ('bottom', 1.5),
                     ('header', 0.5), ('footer', 0.6)):
        setattr(ws.page_margins, lado, cm / 2.54)
    ws.print_title_rows = f'{fila_enc}:{fila_enc}'
    # En el pie '&' abre un código, y Excel rechaza más de 255 caracteres.
    ws.oddFooter.left.text = titulo[:100].replace('&', '&&')
    ws.oddFooter.right.text = 'Página &P de &N'


def _logo():
    """Logo de la marca reducido a LOGO_PX, o None (sin logo o ilegible)."""
    datos, _mime = logo_marca()
    if not datos:
        return None
    try:
        png = BytesIO()
        # A PNG: Excel no abre WebP. Al triple de tamaño, para que imprima nítido.
        with ImagenPIL.open(BytesIO(datos), formats=('PNG', 'JPEG', 'WEBP')) as original:
            original.thumbnail([3 * lado for lado in LOGO_PX])
            original.convert('RGBA').save(png, 'PNG')
        logo = Image(png)
    except Exception:
        logger.warning('Excel sin logo: imagen ilegible', exc_info=True)
        return None
    escala = min(LOGO_PX[0] / logo.width, LOGO_PX[1] / logo.height)
    logo.width, logo.height = round(logo.width * escala), round(logo.height * escala)
    return logo


def celda_segura(ws, valor, **estilo):
    """Celda que nunca queda como fórmula.

    openpyxl interpreta strings que empiezan con '=' como fórmula: un nombre de
    usuario/tipo con ``=HYPERLINK(...)`` se ejecutaría al abrir el .xlsx.
    """
    celda = WriteOnlyCell(ws, value=valor)
    if celda.data_type == 'f':
        celda.data_type = 's'
    for nombre, val in estilo.items():
        setattr(celda, nombre, val)
    return celda
