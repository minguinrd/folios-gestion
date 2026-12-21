"""Fase 3 — los PDF deben escapar HTML inyectado en nombres (centros, usuarios, tipos)."""

import pytest

try:
    import weasyprint
except OSError as exc:
    pytest.skip(f'weasyprint sin libpango (solo Docker): {exc}', allow_module_level=True)


class _FakeHTML:
    captured = []

    def __init__(self, string=None, **kwargs):
        _FakeHTML.captured.append(string)

    def write_pdf(self):
        return b'%PDF-1.4 fake'


def _seed_nombres_con_html(app, tipo, centro):
    from app.extensions import db
    from app.models.usuario import Usuario

    tipo.name = 'Defunciones<script>alert(1)</script>'
    centro.name = '<img src=x onerror=alert(2)>'
    operador = Usuario.query.filter_by(username='operador').one()
    operador.username = '<b>usuario</b>'
    db.session.commit()


def test_reportes_pdf_escapa_html_inyectado(auth_client, app, tipo, centro, folio_entregado, monkeypatch):
    _seed_nombres_con_html(app, tipo, centro)
    _FakeHTML.captured = []
    monkeypatch.setattr(weasyprint, 'HTML', _FakeHTML)

    resp = auth_client.get('/reportes/export/pdf')

    assert resp.status_code == 200
    assert resp.headers['Content-Type'] == 'application/pdf'
    assert len(_FakeHTML.captured) == 1, 'el PDF no se generó'
    html = _FakeHTML.captured[0]
    assert '<script>alert(1)</script>' not in html, 'HTML sin escapar en PDF de reportes'
    assert '<img src=x onerror=alert(2)>' not in html, 'HTML sin escapar en PDF de reportes'
    assert '&lt;script&gt;' in html, 'el HTML no contiene el texto escapado'


def test_centros_pdf_escapa_html_inyectado(admin_client, app, tipo, centro, folio_entregado, monkeypatch):
    _seed_nombres_con_html(app, tipo, centro)
    _FakeHTML.captured = []
    monkeypatch.setattr(weasyprint, 'HTML', _FakeHTML)

    resp = admin_client.get(f'/centros/{centro.id}/export/pdf')

    assert resp.status_code == 200
    assert len(_FakeHTML.captured) == 1, 'el PDF no se generó'
    html = _FakeHTML.captured[0]
    assert '<img src=x onerror=alert(2)>' not in html, 'HTML sin escapar en PDF de centros'
    assert '<b>usuario</b>' not in html, 'HTML sin escapar en PDF de centros'
    assert '&lt;img src=x' in html, 'el HTML no contiene el texto escapado'


def _capturar(folio):
    """El PDF de BIRMM solo lleva folios capturados."""
    from app.models.defuncion_dato import DefuncionDato
    from app.models.usuario import Usuario
    operador = Usuario.query.filter_by(username='operador').one()
    return DefuncionDato(folio_id=folio.id, edad=30, pregunta14=1, user_id=operador.id)


def test_defunciones_pdf_escapa_html_inyectado(admin_client, app, tipo, centro, folio_entregado, monkeypatch):
    from app.extensions import db
    tipo.captura_defuncion = True
    db.session.add(_capturar(folio_entregado))
    db.session.commit()
    _seed_nombres_con_html(app, tipo, centro)
    _FakeHTML.captured = []
    monkeypatch.setattr(weasyprint, 'HTML', _FakeHTML)

    resp = admin_client.get('/defunciones/export/pdf')

    assert resp.status_code == 200
    html = _FakeHTML.captured[-1]
    assert '<script>' not in html and '<img src=x' not in html
    assert '&lt;script&gt;' in html
    assert 'BIRMM' in html
    assert '<th>Pregunta 14</th>' in html


def test_defunciones_pdf_real(admin_client, tipo, folio_entregado):
    from app.extensions import db
    tipo.captura_defuncion = True
    db.session.add(_capturar(folio_entregado))
    db.session.commit()
    resp = admin_client.get('/defunciones/export/pdf')
    assert resp.status_code == 200
    assert resp.data.startswith(b'%PDF')



def test_pdf_bytes_rechaza_file_y_http(tmp_path, caplog):
    from app.services.pdf import pdf_bytes
    secreto = tmp_path / 'secreto.png'
    secreto.write_bytes(b'x')
    pdf = pdf_bytes(f'<img src="{secreto.as_uri()}"><img src="http://127.0.0.1:9/x.png">')
    assert pdf.startswith(b'%PDF')
    rechazos = [r.getMessage() for r in caplog.records if 'disallowed protocol' in r.getMessage()]
    assert len(rechazos) == 2
