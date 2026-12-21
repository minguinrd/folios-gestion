"""Conduce de entrega: PDF de cada entrega (modelo de Conduces/templates) y
llegada al detalle de la entrega tras registrarla, donde está su botón."""
import pytest

from app.models.entrega import Entrega
from tests.conftest import make_folio
from app.extensions import db


def _capturar_html(monkeypatch):
    try:
        import weasyprint
    except OSError as exc:
        pytest.skip(f'weasyprint sin libpango (solo Docker): {exc}')
    capturado = []

    class _FakeHTML:
        def __init__(self, string=None, **kwargs):
            capturado.append(string)

        def write_pdf(self):
            return b'%PDF-1.4 fake'

    monkeypatch.setattr(weasyprint, 'HTML', _FakeHTML)
    return capturado


def test_registrar_entrega_lleva_al_detalle_con_conduce(auth_client, tipo, centro):
    folios = [make_folio(tipo, anio=2026, numero=n) for n in (3001, 3002, 3003, 3010)]
    db.session.commit()
    resp = auth_client.post('/entregas/create', follow_redirects=True, data={
        'folio_ids': [f.id for f in folios], 'centroId': centro.id,
        'fechaEntrega': '18/12/2026', 'recibidoPor': 'Ana Pérez'})
    entrega = Entrega.query.one()
    assert resp.request.path == f'/entregas/{entrega.id}'
    html = resp.get_data(as_text=True)
    assert '1 entrega registrada con 4 folios' in html and 'Conduce de entrega' in html
    assert f'href="/entregas/{entrega.id}/conduce"' in html


def test_conduce_pdf_con_rangos_centro_y_firmas(auth_client, tipo, centro, monkeypatch):
    folios = [make_folio(tipo, anio=2026, numero=n) for n in (3001, 3002, 3003, 3010)]
    db.session.commit()
    auth_client.post('/entregas/create', data={
        'folio_ids': [f.id for f in folios], 'centroId': centro.id,
        'fechaEntrega': '18/12/2026', 'recibidoPor': 'Ana Pérez'})
    entrega = Entrega.query.one()
    capturado = _capturar_html(monkeypatch)
    resp = auth_client.get(f'/entregas/{entrega.id}/conduce')
    assert resp.status_code == 200 and resp.mimetype == 'application/pdf'
    html = capturado[0]
    assert 'Conduce de Entrega de Certificados de Estadísticas Vitales' in html
    assert centro.name in html and '18/12/2026' in html
    assert 'Ana Pérez' not in html  # «Recibido por» se llena a mano
    assert f'{tipo.name} <span class="marca">X</span>' in html
    assert '<td class="c">3001</td><td class="c">3003</td>' in html   # rango consecutivo
    assert '<td class="c">3010</td><td class="c">3010</td>' in html
    assert html.count('<tr><td class="c">') == 15                   # 2 rangos + 13 vacíos
    assert 'data:image/png;base64,' in html
