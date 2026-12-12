"""Componente de tabla de ítems estilo factura (components/factura_items.html + factura_items.js)."""
import re
from pathlib import Path

STATIC = Path(__file__).resolve().parent.parent / 'app' / 'static'


def test_listbox_respeta_data_sin_listbox():
    # El select oculto que alimenta confirmar.js y el POST no debe volverse lista de casillas.
    main = (STATIC / 'js' / 'main.js').read_text(encoding='utf-8')
    assert "querySelectorAll('select[multiple]:not([data-sin-listbox])')" in main


def test_factura_items_sin_innerhtml_con_datos():
    js = (STATIC / 'js' / 'factura_items.js').read_text(encoding='utf-8')
    asignaciones = re.findall(r"innerHTML\s*=\s*([^;]+);", js)
    assert all(a.strip() in ("''", '""') for a in asignaciones), asignaciones
    assert 'window.FacturaItems' in js
