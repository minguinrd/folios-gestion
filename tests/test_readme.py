"""El README (portada de GitHub) no puede quedar atrás del código.

Cada migración nueva y cada módulo nuevo deben aparecer en él; si no, estos
tests fallan y obligan a actualizarlo junto con el cambio.
"""
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
README = (RAIZ / 'README.md').read_text(encoding='utf-8')
MIGRACIONES = sorted(p.stem for p in (RAIZ / 'migrations' / 'versions').glob('0*.py'))


def test_readme_lista_todas_las_migraciones():
    faltan = [m for m in MIGRACIONES if m not in README]
    assert not faltan, f'el README no menciona las migraciones: {faltan}'


def test_readme_stamp_de_init_db_apunta_a_la_ultima_revision():
    # init_db.py usa create_all con los modelos actuales: el esquema ya tiene
    # todo hasta la última migración, y stamp a una anterior haría fallar el upgrade.
    assert f'flask db stamp {MIGRACIONES[-1]}' in README


def test_readme_documenta_cada_modulo(app):
    # auth y main no son módulos de usuario; pwa/main no tienen prefijo.
    prefijos = sorted(bp.url_prefix for nombre, bp in app.blueprints.items()
                      if bp.url_prefix and nombre != 'auth')
    faltan = [p for p in prefijos if f'`{p}' not in README]
    assert not faltan, f'el README no documenta los módulos: {faltan}'


def test_readme_cita_la_version_vigente():
    version = (RAIZ / 'VERSION').read_text().strip()
    assert f'`{version}`' in README
