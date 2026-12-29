"""Módulo admin de marca: nombre, subtítulo, logo y favicon de la app."""

from flask import Blueprint, abort, flash, redirect, render_template, url_for
from flask_login import current_user

from app.decorators import admin_required
from app.extensions import db, limiter
from app.marca.forms import MarcaForm
from app.models.marca import get_marca
from app.services.audit import log_audit
from app.services.imagenes import imagen_response, leer_imagen

marca_bp = Blueprint('marca', __name__, url_prefix='/marca')


def _vista(form):
    return render_template('marca/index.html', form=form, cfg=get_marca())


def _snapshot(cfg):
    return {
        'nombre': cfg.nombre,
        'titulo_sufijo': cfg.titulo_sufijo,
        'subtitulo': cfg.subtitulo,
        'institucion': cfg.institucion,
        'departamento': cfg.departamento,
        'memo_prefijo': cfg.memo_prefijo,
        'tiene_logo': bool(cfg.logo),
        'tiene_favicon': bool(cfg.favicon),
    }


@marca_bp.route('/logo')
@limiter.exempt
def logo():
    """Logo público (lo necesita la página de login, sin sesión)."""
    cfg = get_marca()
    if not cfg.logo:
        abort(404)
    return imagen_response(cfg.logo, cfg.logo_mime)


@marca_bp.route('/favicon')
@limiter.exempt
def favicon():
    """Favicon público: se pide en cada carga de página."""
    cfg = get_marca()
    if not cfg.favicon:
        abort(404)
    return imagen_response(cfg.favicon, cfg.favicon_mime)


@marca_bp.route('/')
@admin_required
def index():
    form = MarcaForm()
    cfg = get_marca()
    form.nombre.data = cfg.nombre
    form.titulo_sufijo.data = cfg.titulo_sufijo
    form.subtitulo.data = cfg.subtitulo
    form.institucion.data = cfg.institucion
    form.departamento.data = cfg.departamento
    form.memo_prefijo.data = cfg.memo_prefijo
    return _vista(form)


@marca_bp.route('/', methods=['POST'])
@admin_required
def guardar():
    form = MarcaForm()
    if not form.validate_on_submit():
        return _vista(form)

    errores = []
    subidas = {}
    for campo, etiqueta in (('logo', 'Logo'), ('favicon', 'Favicon')):
        archivo = getattr(form, campo).data
        if archivo and archivo.filename:
            imagen = leer_imagen(archivo, etiqueta, errores)
            if imagen is not None:
                subidas[campo] = imagen
    if errores:
        for error in errores:
            flash(error, 'danger')
        return _vista(form)

    cfg = get_marca()
    antes = _snapshot(cfg)
    cfg.nombre = form.nombre.data.strip()
    cfg.titulo_sufijo = (form.titulo_sufijo.data or '').strip()
    cfg.subtitulo = (form.subtitulo.data or '').strip()
    # Vacío se guarda como NULL: la UI y los PDF usan el texto por defecto.
    cfg.institucion = (form.institucion.data or '').strip() or None
    cfg.departamento = (form.departamento.data or '').strip() or None
    cfg.memo_prefijo = form.memo_prefijo.data  # ya en mayúsculas; vacío = DPSS1
    for campo, (datos, mime) in subidas.items():
        setattr(cfg, campo, datos)
        setattr(cfg, f'{campo}_mime', mime)

    log_audit(
        current_user.id, 'UPDATE', 'marca_config', cfg.id, antes,
        {**_snapshot(cfg), **{f'{c}_nuevo': True for c in subidas}},
    )
    db.session.commit()
    flash('Marca guardada.', 'success')
    return redirect(url_for('marca.index'))


def _quitar(campo, etiqueta):
    cfg = get_marca()
    antes = _snapshot(cfg)
    setattr(cfg, campo, None)
    setattr(cfg, f'{campo}_mime', None)
    log_audit(current_user.id, 'UPDATE', 'marca_config', cfg.id, antes, _snapshot(cfg))
    db.session.commit()
    flash(f'{etiqueta} eliminado.', 'success')
    return redirect(url_for('marca.index'))


@marca_bp.route('/quitar-logo', methods=['POST'])
@admin_required
def quitar_logo():
    return _quitar('logo', 'Logo')


@marca_bp.route('/quitar-favicon', methods=['POST'])
@admin_required
def quitar_favicon():
    return _quitar('favicon', 'Favicon')
