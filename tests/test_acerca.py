"""Página «Acerca de»: visible para cualquier usuario con sesión."""

from app.version import leer_version


def test_exige_sesion(client):
    resp = client.get('/acerca')
    assert resp.status_code == 302 and '/auth/login' in resp.location


def test_muestra_version_y_se_enlaza_desde_el_menu(auth_client):
    text = auth_client.get('/acerca').get_data(as_text=True)
    assert f'<dd class="col-sm-8">{leer_version()}</dd>' in text
    assert 'Dirección Provincial de Salud Santiago 1' in text
    assert 'Dom Hernandez' in text and 'Colaboradores' in text
    assert 'href="/acerca"' in text.split('class="sidebar-footer"')[1].split('</div>')[0]
