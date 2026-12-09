"""resolver_filas: emparejamiento folio/año/tipo compartido por las importaciones."""

from app.extensions import db
from app.models.tipo_certificado import TipoCertificado
from app.services.emparejar_folios import resolver_filas
from tests.conftest import make_folio


def _fila(folio, anio=None, tipo=None):
    return {'folio': folio, 'anio': anio, 'tipo': tipo}


def test_resuelve_unico(app, tipo):
    f = make_folio(tipo, 2026, 1000)
    db.session.commit()
    [r] = resolver_filas([_fila(1000)])
    assert r['error'] is None
    assert r['obj'].id == f.id
    assert r['n'] == 1 and r['folio'] == 1000


def test_ambiguo_sin_anio(app, tipo):
    make_folio(tipo, 2025, 1000, rangoId=1)
    make_folio(tipo, 2026, 1000, rangoId=2)
    db.session.commit()
    [r] = resolver_filas([_fila(1000)])
    assert r['error'] == 'Ambiguo: indique año y tipo'
    assert r['obj'] is None


def test_desambigua_con_anio_y_tipo(app, tipo):
    otro = TipoCertificado(name='Nacimientos')
    db.session.add(otro)
    db.session.flush()
    make_folio(tipo, 2026, 1000, rangoId=1)
    esperado = make_folio(otro, 2026, 1000, rangoId=2)
    db.session.commit()
    [r] = resolver_filas([_fila(1000, 2026, 'nacimientos')])
    assert r['error'] is None and r['obj'].id == esperado.id


def test_repetido_mismo_folio_por_claves_distintas(app, tipo):
    make_folio(tipo, 2026, 1000)
    db.session.commit()
    r1, r2 = resolver_filas([_fila(1000), _fila(1000, 2026)])
    assert r1['error'] is None
    assert r2['error'] == 'Repetido en el archivo' and r2['obj'] is None


def test_no_existe(app, tipo):
    [r] = resolver_filas([_fila(5)])
    assert r['error'] == 'No existe'


def test_tipo_desconocido(app, tipo):
    [r] = resolver_filas([_fila(5, None, 'Bodas')])
    assert r['error'] == 'Tipo desconocido'


def test_numero_y_anio_invalidos(app, tipo):
    r1, r2 = resolver_filas([_fila('abc'), _fila(5, 1800)])
    assert r1['error'] == 'Número inválido'
    assert r2['error'] == 'Año inválido'


def test_conserva_fila_original(app, tipo):
    make_folio(tipo, 2026, 7)
    db.session.commit()
    fila = {'folio': 7, 'anio': None, 'tipo': None, 'edad': 33}
    [r] = resolver_filas([fila])
    assert r['fila'] is fila


def test_solo_tipos_acota_filas_sin_tipo(app, tipo):
    otro = TipoCertificado(name='Nacimientos')
    db.session.add(otro)
    db.session.flush()
    make_folio(otro, 2026, 1000, rangoId=2)
    f = make_folio(tipo, 2026, 1000, rangoId=1)
    db.session.commit()
    [r] = resolver_filas([_fila(1000)], solo_tipos={tipo.id})
    assert r['error'] is None and r['obj'].id == f.id
    [r] = resolver_filas([_fila(1000, None, 'Nacimientos')], solo_tipos={tipo.id})
    assert r['error'] is None and r['obj'].tipoCert_id == otro.id
