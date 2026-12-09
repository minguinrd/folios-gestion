"""Textos cortos del proyecto en sus páginas públicas: una sola fuente.

Los usan `dockerhub_descripcion.py` (Docker Hub, tope de 100 caracteres) y
`github_descripcion.py` (campo «About» del repo, tope de 350). Cuando el
sistema gane o pierda un módulo, se cambia aquí y la próxima publicación
(`publicar_imagen.sh`) actualiza ambos sitios.
"""

# Docker Hub cuenta BYTES, no caracteres (cada tilde son 2): ≤100 bytes en UTF-8.
HUB_CORTA = ('Folios de certificados: recepción, entregas, devoluciones, '
             'escaneos, defunciones y reportes.')

GITHUB = ('Sistema de seguimiento de folios de certificados (Flask + MariaDB) para una '
          'Dirección Provincial de Salud: recepción, entregas, devoluciones, escaneos, '
          'defunciones, reportes y dashboard.')
