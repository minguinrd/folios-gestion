def test_update_status_body_null_devuelve_400(auth_client, app, folio):
    """Body JSON `null` no debe tumbar la ruta con 500."""
    resp = auth_client.post(
        '/folios/update-status',
        data='null',
        content_type='application/json',
    )
    assert resp.status_code == 400, f'esperaba 400, llegó {resp.status_code}'
    assert resp.get_json()['success'] is False


def test_update_status_sin_flags_devuelve_400(auth_client, app, folio):
    """Falta digitado/escaneado/nulo → 400, no sobrescribir con None."""
    resp = auth_client.post(
        '/folios/update-status',
        json={'folio_ids': [folio.id]},
    )
    assert resp.status_code == 400, f'esperaba 400, llegó {resp.status_code}'


def test_update_status_tipos_invalidos_devuelve_400(auth_client, app, folio):
    resp = auth_client.post(
        '/folios/update-status',
        json={'folio_ids': 'no-es-lista', 'digitado': 'yes', 'escaneado': 1, 'nulo': {}},
    )
    assert resp.status_code == 400, f'esperaba 400, llegó {resp.status_code}'


def test_update_status_valido_actualiza_y_responde_200(auth_client, app, folio):
    folio.escaneado = True  # escaneado no se edita a mano: el cuerpo lo ignora
    from app.extensions import db as _db
    _db.session.commit()
    resp = auth_client.post(
        '/folios/update-status',
        json={'folio_ids': [folio.id], 'digitado': True, 'escaneado': False, 'nulo': False},
    )
    assert resp.status_code == 200
    body = resp.get_json()
    assert body['success'] is True

    from app.extensions import db
    from app.models.folio import Folio
    updated = db.session.get(Folio, folio.id)
    assert updated.digitado is True
    assert updated.escaneado is True
    assert updated.nulo is False


def test_update_status_sin_permisos_devuelve_403(client, app, folio):
    """Rol 'lectura' no puede editar (403), no 200."""
    from tests.conftest import make_user
    make_user('lectura', 'lectura')
    client.post('/auth/login', data={'username': 'lectura', 'password': 'pass12345'})

    resp = client.post(
        '/folios/update-status',
        json={'folio_ids': [folio.id], 'digitado': True, 'escaneado': False, 'nulo': False},
    )
    assert resp.status_code == 403


def test_botones_digitado_y_nulo_solo_en_folios_devueltos(admin_client, app, tipo):
    from app.extensions import db
    from tests.conftest import make_folio
    devuelto = make_folio(tipo, anio=2026, numero=5001)
    devuelto.estado = 'devuelto'
    make_folio(tipo, anio=2026, numero=5002)  # disponible
    db.session.commit()
    html = admin_client.get('/folios/?anioCert=2026').get_data(as_text=True)
    assert html.count('data-marcar-folio="digitado"') == 1
    assert html.count('data-marcar-folio="nulo"') == 1
    assert f'data-id="{devuelto.id}"' in html
    assert 'data-editar-estado' not in html and 'statusModal' not in html


def test_update_status_guarda_comentario_en_el_folio(auth_client, app, folio):
    from app.models.audit_log import AuditLog
    from app.models.folio_comentario import FolioComentario
    resp = auth_client.post('/folios/update-status', json={
        'folio_ids': [folio.id], 'digitado': False, 'nulo': True,
        'comentario': '  Llegó roto  '})
    assert resp.status_code == 200
    c = FolioComentario.query.filter_by(folio_id=folio.id).one()
    assert c.texto == 'Llegó roto'
    assert AuditLog.query.filter_by(tabla='folio_comentarios', registro_id=c.id).count() == 1


def test_update_status_comentario_vacio_no_crea_nada(auth_client, app, folio):
    from app.models.folio_comentario import FolioComentario
    resp = auth_client.post('/folios/update-status', json={
        'folio_ids': [folio.id], 'digitado': False, 'nulo': True, 'comentario': '   '})
    assert resp.status_code == 200
    assert FolioComentario.query.count() == 0


def test_update_status_comentario_invalido_devuelve_400(auth_client, app, folio):
    from app.models.folio_comentario import FolioComentario
    for malo in (123, 'x' * 1001):
        resp = auth_client.post('/folios/update-status', json={
            'folio_ids': [folio.id], 'digitado': False, 'nulo': True, 'comentario': malo})
        assert resp.status_code == 400
    assert FolioComentario.query.count() == 0


def test_update_status_solo_cambia_la_bandera_enviada(auth_client, app, folio):
    """Un botón con la página vieja reenviaba la otra bandera y pisaba lo que
    otro usuario marcó entretanto (p. ej. Digitado deshacía un Nulo)."""
    from app.extensions import db
    from app.models.folio import Folio
    folio.nulo = True  # lo marcó otro usuario después de cargar la página
    db.session.commit()

    resp = auth_client.post('/folios/update-status',
                            json={'folio_ids': [folio.id], 'digitado': True})
    assert resp.status_code == 200
    f = db.session.get(Folio, folio.id)
    assert f.digitado is True
    assert f.nulo is True, 'marcar digitado no debe tocar nulo'

    resp = auth_client.post('/folios/update-status',
                            json={'folio_ids': [folio.id], 'nulo': False})
    assert resp.status_code == 200
    f = db.session.get(Folio, folio.id)
    assert (f.digitado, f.nulo) == (True, False), 'desmarcar nulo no debe tocar digitado'


def test_update_status_bandera_no_booleana_devuelve_400(auth_client, app, folio):
    resp = auth_client.post('/folios/update-status',
                            json={'folio_ids': [folio.id], 'digitado': True, 'nulo': 'no'})
    assert resp.status_code == 400
