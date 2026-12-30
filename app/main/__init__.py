from datetime import timedelta

from flask import Blueprint, jsonify, redirect, render_template, url_for
from flask_login import current_user, login_required
from sqlalchemy import update

from app.extensions import db, limiter
from app.models import Usuario
from app.utils import utcnow

main_bp = Blueprint('main', __name__)

# Una pestaña late cada 30 s (main.js): 90 s tolera un latido perdido.
VENTANA_EN_LINEA = timedelta(seconds=90)


@main_bp.route('/')
def index():
    return redirect(url_for('dashboard.index'))


@main_bp.route('/acerca')
@login_required
def acerca():
    return render_template('main/acerca.html')


@main_bp.route('/api/en-linea')
@login_required
@limiter.exempt
def api_en_linea():
    """Latido de presencia + usuarios activos en la ventana (nombre y foto).

    Lo ve cualquier usuario autenticado: no agregar email, rol ni username.
    El estado vive en la DB porque gunicorn corre 4 workers.
    """
    ahora = utcnow()
    # UPDATE directo sin cargar el usuario. `updated_at=Usuario.updated_at`
    # anula su onupdate (también se dispara en UPDATE Core): un latido no es
    # una edición.
    db.session.execute(
        update(Usuario).where(Usuario.id == current_user.id)
        .values(ultima_actividad=ahora, updated_at=Usuario.updated_at)
    )
    db.session.commit()
    usuarios = Usuario.query.filter(
        Usuario.activo.is_(True),
        Usuario.ultima_actividad >= ahora - VENTANA_EN_LINEA,
    ).order_by(Usuario.name, Usuario.id).all()
    return jsonify(total=len(usuarios), usuarios=[
        {'nombre': u.name or u.username, 'foto': u.foto_url(), 'yo': u.id == current_user.id}
        for u in usuarios
    ])
