"""Mi perfil: cada usuario cambia su nombre, su foto y su contraseña.

Los cambios son siempre sobre `current_user` (solo la foto se puede ver de otros).
Usuario, email y rol los sigue cambiando solo quien gestiona usuarios.
"""

from flask import Blueprint, abort, flash, redirect, render_template, url_for
from flask_login import current_user, login_required

from app.extensions import db, limiter
from app.models import Usuario
from app.perfil.forms import ContrasenaForm, PerfilForm
from app.services.audit import log_audit
from app.services.imagenes import imagen_response, leer_imagen
from app.services.queries import get_or_404

perfil_bp = Blueprint('perfil', __name__, url_prefix='/perfil')

# perfil.js la reduce a ~30 KB antes de subirla. El tope evita que las fotos
# hagan crecer el respaldo .json por encima de MAX_CONTENT_LENGTH.
FOTO_MAX_BYTES = 200 * 1024


def _pagina(form=None, form_clave=None):
    # prefix: dos formularios en la misma página no repiten ids (csrf_token).
    return render_template(
        'perfil/index.html',
        form=form or PerfilForm(formdata=None, name=current_user.name),
        form_clave=form_clave or ContrasenaForm(formdata=None, prefix='clave'),
        foto_max_kb=FOTO_MAX_BYTES // 1024)


@perfil_bp.route('/')
@login_required
def index():
    return _pagina()


@perfil_bp.route('/', methods=['POST'])
@login_required
def guardar():
    form = PerfilForm()
    if not form.validate_on_submit():
        return _pagina(form=form)

    imagen = None
    if form.foto.data and form.foto.data.filename:
        errores = []
        imagen = leer_imagen(form.foto.data, 'Foto', errores, FOTO_MAX_BYTES)
        if errores:
            form.foto.errors = errores
            return _pagina(form=form)

    antes = {'name': current_user.name}
    despues = {'name': form.name.data.strip()}
    current_user.name = despues['name']
    if imagen:
        current_user.foto, current_user.foto_mime = imagen
        despues['foto_nueva'] = True
    if antes != despues:
        log_audit(current_user.id, 'UPDATE', 'usuarios', current_user.id, antes, despues)
    db.session.commit()
    flash('Perfil actualizado.', 'success')
    return redirect(url_for('perfil.index'))


@perfil_bp.route('/contrasena', methods=['POST'])
@limiter.limit('10/minute')
@login_required
def contrasena():
    form = ContrasenaForm(prefix='clave')
    valido = form.validate_on_submit()
    if valido and not current_user.check_password(form.actual.data):
        form.actual.errors = ['La contraseña actual no es correcta.']
        valido = False
    if not valido:
        return _pagina(form_clave=form)
    current_user.set_password(form.password.data)
    log_audit(current_user.id, 'UPDATE', 'usuarios', current_user.id, None,
              {'password_changed': True})
    db.session.commit()
    flash('Contraseña actualizada.', 'success')
    return redirect(url_for('perfil.index'))


@perfil_bp.route('/quitar-foto', methods=['POST'])
@login_required
def quitar_foto():
    if current_user.foto_mime:
        current_user.foto = current_user.foto_mime = None
        log_audit(current_user.id, 'UPDATE', 'usuarios', current_user.id,
                  {'tiene_foto': True}, {'tiene_foto': False})
        db.session.commit()
    flash('Foto eliminada.', 'success')
    return redirect(url_for('perfil.index'))


@perfil_bp.route('/foto/<int:id>')
@limiter.exempt
@login_required
def foto(id):
    """Foto de un usuario: la piden la barra superior y la lista de en línea."""
    usuario = get_or_404(Usuario, id)
    if not usuario.foto_mime:
        abort(404)
    return imagen_response(usuario.foto, usuario.foto_mime,
                           cache='private, max-age=3600')
