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
