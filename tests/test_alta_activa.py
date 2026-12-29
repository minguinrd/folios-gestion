"""Alta manual: la pantalla no muestra «Activo», así que lo creado nace activo."""

from app.models import Centro, TipoCertificado


def test_centro_nuevo_nace_activo(admin_client):
    admin_client.post('/centros/create', data={'name': 'Centro Nuevo'})
    assert Centro.query.filter_by(name='Centro Nuevo').one().activo is True


def test_tipo_nuevo_nace_activo(admin_client):
    admin_client.post('/certificados/create', data={'name': 'Tipo Nuevo', 'color': '#123456'})
    assert TipoCertificado.query.filter_by(name='Tipo Nuevo').one().activo is True
