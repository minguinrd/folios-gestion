#!/usr/bin/env python3
"""Actualiza el campo «About» (descripción) del repo en GitHub con `gh`.

La descripción del repo no vive en git: se editaba a mano en la web y quedaba
atrasada respecto al sistema. El texto sale de `scripts/descripciones.py`.

Requiere `gh` autenticado (`gh auth status`). Opcional:
  GITHUB_REPO   owner/repo (default: el de `git remote origin`)

Uso:
  scripts/github_descripcion.py            # actualiza
  scripts/github_descripcion.py --dry-run  # muestra qué enviaría
"""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from descripciones import GITHUB  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
REPO_DEFAULT = 'minguinrd/folios-gestion'


def repo_actual():
    """owner/repo de `origin`; si no se puede leer, el default."""
    if os.environ.get('GITHUB_REPO'):
        return os.environ['GITHUB_REPO']
    try:
        url = subprocess.run(['git', 'remote', 'get-url', 'origin'], cwd=RAIZ,
                             capture_output=True, text=True, check=True).stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return REPO_DEFAULT
    m = re.search(r'github\.com[:/]([^/]+/[^/]+?)(?:\.git)?$', url)
    return m.group(1) if m else REPO_DEFAULT


def main(argv):
    repo = repo_actual()
    if '--dry-run' in argv:
        print(f'[github] repo: {repo}')
        print(f'[github] descripción ({len(GITHUB)}): {GITHUB}')
        return 0
    if shutil.which('gh') is None:
        print('[github] Falta el CLI `gh`.', file=sys.stderr)
        return 2
    r = subprocess.run(['gh', 'repo', 'edit', repo, '--description', GITHUB],
                       capture_output=True, text=True)
    if r.returncode != 0:
        print(f'[github] ERROR: {r.stderr.strip()[:300]}', file=sys.stderr)
        return 1
    print(f'[github] Descripción de {repo} actualizada.')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
