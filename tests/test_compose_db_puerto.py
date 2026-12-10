"""Puerto de MariaDB en los compose: la LAN es opt-in en el despliegue.

El compose de desarrollo publica 3306 en 0.0.0.0 (cómodo para DBeaver). El de
despliegue corre en un servidor: el default debe ser 127.0.0.1, y exponer la
base a la red exige poner DB_PUBLISH_BIND a propósito en .env.
"""
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def _servicio_db(archivo):
    texto = (RAIZ / archivo).read_text(encoding='utf-8')
    inicio = texto.index('\n  db:\n')
    fin = texto.index('\n  redis:\n', inicio)
    return texto[inicio:fin]


def test_deploy_publica_mariadb_solo_en_localhost_por_defecto():
    db = _servicio_db('docker-compose.deploy.yml')
    assert '"${DB_PUBLISH_BIND:-127.0.0.1}:${DB_PUBLISH_PORT:-3306}:3306"' in db


def test_deploy_nunca_defaultea_a_todas_las_interfaces():
    assert '0.0.0.0' not in _servicio_db('docker-compose.deploy.yml')


def test_desarrollo_publica_mariadb_en_la_lan_por_defecto():
    db = _servicio_db('docker-compose.yml')
    assert '"${DB_PUBLISH_BIND:-0.0.0.0}:${DB_PUBLISH_PORT:-3306}:3306"' in db
