"""Centros solo admin/grant, orden del menú del operador, año en Nueva entrega, Reportes sin Disponibles."""

import re

from app.extensions import db
from app.models.permiso_usuario import PermisoUsuario
from tests.conftest import make_folio


def test_operador_sin_grant_no_entra_a_centros(auth_client, centro):
    for url in ('/centros/', f'/centros/{centro.id}/detail', '/centros/export/excel'):
        resp = auth_client.get(url)
        assert resp.status_code == 302 and '/dashboard' in resp.headers['Location'], url


def test_operador_conserva_sugerido_de_nueva_entrega(auth_client, centro):
    assert auth_client.get(f'/centros/{centro.id}/api/sugeridos').status_code == 200


def test_grant_de_centros_da_acceso_y_menu(app, client, operador, centro):
    db.session.add(PermisoUsuario(user_id=operador.id, permiso='centros.importar'))
    db.session.commit()
    client.post('/auth/login', data={'username': operador.username, 'password': 'pass12345'})
    resp = client.get('/centros/')
    assert resp.status_code == 200
    assert 'href="/centros/"' in resp.get_data(as_text=True)


def test_admin_entra_a_centros(admin_client, centro):
    assert admin_client.get('/centros/').status_code == 200


def _menu_operacion(html):
    seccion = html.split('>Operación<', 1)[1].split('sidebar-section', 1)[0]
    return re.findall(r'</i>\s*([^<]+?)\s*</a>', seccion)


def test_orden_del_menu_operador(auth_client):
    html = auth_client.get('/dashboard/').get_data(as_text=True)
    assert _menu_operacion(html) == ['Dashboard', 'Devoluciones', 'Memorándums', 'Entregas', 'Estados', 'Reportes']


def test_admin_conserva_orden_de_flujo(admin_client):
    menu = _menu_operacion(admin_client.get('/dashboard/').get_data(as_text=True))
    assert menu[:3] == ['Dashboard', 'Recepción Nivel Central', 'Estados'] and 'Centros' in menu


def test_folios_disponibles_filtra_por_anio(auth_client, app, tipo):
    viejo = make_folio(tipo, anio=2025, numero=500)
    nuevo = make_folio(tipo, anio=2026, numero=501)
    db.session.commit()
    ids = lambda qs: {f['id'] for f in auth_client.get(
        f'/entregas/api/folios-disponibles?tipo={tipo.id}{qs}').get_json()}
    assert ids('&anio=2025') == {viejo.id}
    assert ids('&anio=2026') == {nuevo.id}
    assert ids('&anio=') == {viejo.id, nuevo.id}


def test_create_entrega_muestra_filtro_anio(auth_client, app, tipo):
    html = auth_client.get('/entregas/create').get_data(as_text=True)
    # Cada renglón trae su año, el año en curso por defecto.
    assert 'data-campo="anio"' in html
    from datetime import date
    assert f'<option value="{date.today().year}" selected>' in html


def test_reportes_sin_disponibles(auth_client):
    html = auth_client.get('/reportes/').get_data(as_text=True)
    assert 'statDisponibles' not in html
    assert 'value="disponible"' not in html
