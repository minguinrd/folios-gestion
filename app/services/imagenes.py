"""Imágenes subidas por usuarios y guardadas como BLOB (marca y foto de perfil)."""

from flask import Response

from app.models.marca import IMAGEN_MAX_BYTES, MIME_POR_EXTENSION


def leer_imagen(archivo, etiqueta, errores, max_bytes=IMAGEN_MAX_BYTES):
    """Lee y valida la subida. Devuelve (bytes, mime) o None (error en `errores`)."""
    datos = archivo.read()
    if len(datos) > max_bytes:
        errores.append(f'{etiqueta}: máximo {max_bytes // 1024} KB.')
        return None
    mime = MIME_POR_EXTENSION.get((archivo.filename or '').rpartition('.')[2].lower())
    if mime is None:
        errores.append(f'{etiqueta}: formato no permitido (PNG, JPG o WEBP).')
        return None
    if not datos:
        errores.append(f'{etiqueta}: el archivo está vacío.')
        return None
    return datos, mime


def imagen_response(blob, mime, cache='public, max-age=3600'):
    if not mime:
        mime = 'image/png'
    # Mime fuera de la lista segura (SVG heredado de versiones viejas o
    # inyectado vía respaldo): entregarlo con su MIME real lo convierte en
    # un documento ejecutable en la app. Se descarga, no se muestra.
    if mime not in MIME_POR_EXTENSION.values():
        return Response(blob, mimetype='application/octet-stream', headers={
            'X-Content-Type-Options': 'nosniff',
            'Content-Disposition': 'attachment',
            'Cache-Control': cache,
        })
    return Response(blob, mimetype=mime, headers={
        'X-Content-Type-Options': 'nosniff',
        'Cache-Control': cache,
    })
