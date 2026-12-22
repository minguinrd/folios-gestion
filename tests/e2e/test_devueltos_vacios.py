"""Renglones de Nuevo memorándum/entrega: un devuelto vacío no entra por la
secuencia; solo en un renglón que cubra únicamente devueltos vacíos."""
import os

import pytest

pytestmark = pytest.mark.e2e

JS = os.path.join(os.path.dirname(__file__), '..', '..', 'app', 'static', 'js', 'factura_items.js')


def test_validador_salta_vacios_mezclados(navegador, vigia):
    page = navegador.new_page()
    vigia.vigilar(page)
    page.add_script_tag(path=JS)
    r = page.evaluate("""async () => {
        const items = [5001, 5002, 5003, 5004].map((n) => ({id: n, folio: n, vacio: n === 5002 || n === 5003}));
        const v = FacturaItems.validadorPorFolios(async () => items, 'disponibles');
        const ctx = {usados: new Map()};
        const f = (desde, hasta) => ({tipo: 1, anio: 2027, desde: desde, hasta: hasta});
        return [await v.validar(f(5001, 5004), ctx), await v.validar(f(5002, 5003), ctx),
                await v.validar(f(5002, 5004), ctx)];
    }""")
    page.close()
    mezclado, solo_vacios, otro_mezclado = r
    assert mezclado['ids'] == [5001, 5004] and 'devueltos vacíos se saltan (5002, 5003' in mezclado['mensaje']
    assert 'no:' not in mezclado['mensaje']
    assert solo_vacios['ids'] == [5002, 5003] and '(devueltos vacíos)' in solo_vacios['mensaje']
    assert otro_mezclado['ids'] == [5004]


def test_rango_con_muchos_huecos_dice_los_tramos(navegador, vigia):
    """Caso real: 742505 es el único disponible de su lote y los siguientes
    están en 787677+; antes decía «10 de 45181 disponibles»."""
    page = navegador.new_page()
    vigia.vigilar(page)
    page.add_script_tag(path=JS)
    r = page.evaluate("""async () => {
        const items = [742505, ...Array.from({length: 24}, (_, k) => 787677 + k)]
            .map((n) => ({id: n, folio: n}));
        const v = FacturaItems.validadorPorFolios(async () => items, 'disponibles');
        const f = (desde, hasta) => ({tipo: 1, anio: 2026, desde: desde, hasta: hasta});
        return [await v.validar(f(742505, 787685), {usados: new Map()}),
                await v.validar(f(787677, 787690), {usados: new Map()}),
                FacturaItems.tramos([1, 3, 5, 7, 9, 11, 2], 3)];
    }""")
    page.close()
    saltando, contiguo, cortado = r
    assert saltando['cantidad'] == 10
    assert saltando['mensaje'] == ('10 disponibles en 2 tramos:\n'
                                   '• 742505 (1 folio)\n• 787677–787685 (9 folios)')
    assert contiguo['mensaje'] == '14 de 14 disponibles'
    assert cortado == '1–3, 5, 7, …'
