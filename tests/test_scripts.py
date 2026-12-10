"""Trampas de texto para los scripts de DB (no se pueden ejecutar en CI:
dependen de docker compose con el contenedor db levantado)."""

from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / 'scripts'


def test_restore_db_valida_el_gzip_antes_de_restaurar():
    texto = (SCRIPTS / 'restore_db.sh').read_text(encoding='utf-8')
    assert 'gzip -t' in texto, \
        'sin gzip -t, un dump corrupto restaura vacío y dice "completada"'


def test_restore_db_no_usa_process_substitution():
    texto = (SCRIPTS / 'restore_db.sh').read_text(encoding='utf-8')
    assert '< <(' not in texto, \
        'la process substitution oculta el exit status del decompressor'


def test_dump_db_borra_el_dump_parcial_si_falla():
    texto = (SCRIPTS / 'dump_db.sh').read_text(encoding='utf-8')
    assert 'trap' in texto, \
        'un dump fallido debe borrar el .sql.gz truncado que dejó'


# --- Descripciones públicas (Docker Hub y GitHub) ---------------------------

def _raiz():
    from pathlib import Path
    return Path(__file__).resolve().parent.parent


def _descripciones():
    import importlib.util
    ruta = _raiz() / 'scripts' / 'descripciones.py'
    spec = importlib.util.spec_from_file_location('descripciones', ruta)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def test_descripcion_corta_de_hub_cabe_en_100_bytes():
    # Docker Hub cuenta BYTES (una «ó» son 2): 100 caracteres con tildes lo
    # rechazan con HTTP 400 «Exceeded max number of bytes 100».
    d = _descripciones()
    assert len(d.HUB_CORTA.encode('utf-8')) <= 100, len(d.HUB_CORTA.encode('utf-8'))


def test_descripciones_cubren_los_modulos_principales():
    d = _descripciones()
    for texto in (d.HUB_CORTA, d.GITHUB):
        for palabra in ('recepción', 'entregas', 'devoluciones', 'escaneos', 'defunciones', 'reportes'):
            assert palabra in texto.lower(), f'falta «{palabra}» en: {texto}'


def test_dockerhub_usa_la_descripcion_compartida():
    import importlib.util
    d = _descripciones()
    ruta = _raiz() / 'scripts' / 'dockerhub_descripcion.py'
    spec = importlib.util.spec_from_file_location('dockerhub_descripcion', ruta)
    modulo = importlib.util.module_from_spec(spec)
    import sys
    sys.path.insert(0, str(ruta.parent))
    try:
        spec.loader.exec_module(modulo)
    finally:
        sys.path.remove(str(ruta.parent))
    assert modulo.payload()['description'] == d.HUB_CORTA


def test_github_descripcion_dry_run_no_toca_la_red():
    import subprocess
    r = subprocess.run(['python3', str(_raiz() / 'scripts' / 'github_descripcion.py'), '--dry-run'],
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    assert _descripciones().GITHUB in r.stdout


def test_la_documentacion_publica_sigue_a_VERSION():
    """El README, el compose de deploy y la descripción de Hub citan la versión
    vigente, y Hub y despliegue traen su entrada de novedades: sin esto, subir
    VERSION sin tocar la doc deja a los usuarios con instrucciones atrasadas."""
    raiz = _raiz()
    version = (raiz / 'VERSION').read_text().strip()
    assert f'`{version}`' in (raiz / 'README.md').read_text(), 'README sin el tag vigente'
    assert f'folios-gestion:{version}' in (raiz / 'docker-compose.deploy.yml').read_text()
    hub = (raiz / 'docker-hub-description.md').read_text()
    assert f'folios-gestion:{version}' in hub, 'Hub sin el tag vigente'
    assert f'Novedades de {version}' in hub, 'Hub sin entrada de novedades'
    assert f'a {version}:' in (raiz / 'docs' / 'despliegue.md').read_text(), \
        'despliegue.md sin la entrada «De X a {version}»'


# --- db_root_password.sh: trampas de las fallas que aparecieron probándolo -----

def _root_pw():
    return (SCRIPTS / 'db_root_password.sh').read_text(encoding='utf-8')


def test_db_root_password_sintaxis_valida():
    import subprocess
    r = subprocess.run(['bash', '-n', str(SCRIPTS / 'db_root_password.sh')],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_db_root_password_no_ejecuta_el_env():
    # `source .env` ejecutaría cualquier cosa que haya en el archivo.
    for linea in _root_pw().splitlines():
        t = linea.strip()
        assert not t.startswith('source ') and not t.startswith('. '), linea


def test_db_root_password_exec_sin_stdin():
    # `compose exec -T` hereda el stdin del script y se traga lo que se escriba:
    # la confirmación de `cambiar` leía EOF y salía en silencio.
    texto = _root_pw()
    assert 'dce() { docker compose exec -T "$@" </dev/null; }' in texto
    assert 'dc exec' not in texto, 'usar dce, no dc exec'


def test_db_root_password_respaldo_se_valida_por_el_cierre_del_dump():
    # Una base chica comprime a <1 KB: el tamaño no sirve de criterio.
    texto = _root_pw()
    assert 'Dump completed' in texto
    assert 'gzip -t' in texto


def test_db_root_password_recuperacion_sin_red_y_flush_antes_de_alter():
    texto = _root_pw()
    assert '--skip-grant-tables --skip-networking' in texto
    # Con los grants apagados ALTER USER falla hasta el primer FLUSH PRIVILEGES.
    assert texto.index('sql="FLUSH PRIVILEGES;"') < texto.index("ALTER USER 'root'")


def test_db_root_password_restaura_el_stack_si_falla():
    texto = _root_pw()
    assert 'trap terminar EXIT' in texto
    assert 'docker rm -f "$RECOVERY"' in texto


def test_db_root_password_valida_la_clave_nueva():
    # Va a .env (sed) y a SQL sin escapes: solo caracteres seguros.
    assert '^[A-Za-z0-9._-]{16,}$' in _root_pw()
