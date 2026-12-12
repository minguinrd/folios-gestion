"""Módulo admin de temas: paleta de colores de toda la app (app/services/temas.py)."""

from flask import Blueprint, flash, redirect, render_template, url_for
from flask_login import current_user
from flask_wtf import FlaskForm
from wtforms import RadioField
from wtforms.validators import InputRequired

from app.decorators import admin_required
from app.extensions import db
from app.models.marca import get_marca
from app.services.audit import log_audit
from app.services.temas import TEMAS, tema

temas_bp = Blueprint('temas', __name__, url_prefix='/temas')


class TemaForm(FlaskForm):
    tema = RadioField('Tema', choices=[(c, t['nombre']) for c, t in TEMAS.items()],
                      validators=[InputRequired(message='Elija un tema.')])


@temas_bp.route('/', methods=['GET', 'POST'])
@admin_required
def index():
    cfg = get_marca()
    form = TemaForm()
    if form.validate_on_submit():
        anterior = tema(cfg.tema)['clave']
        if form.tema.data != anterior:
            cfg.tema = form.tema.data
            log_audit(current_user.id, 'UPDATE', 'marca_config', cfg.id,
                      {'tema': anterior}, {'tema': form.tema.data})
            db.session.commit()
        flash(f'Tema «{TEMAS[form.tema.data]["nombre"]}» aplicado a toda la aplicación.', 'success')
        return redirect(url_for('temas.index'))
    if form.tema.data is None:
        form.tema.data = tema(cfg.tema)['clave']
    return render_template('temas/index.html', form=form, temas=TEMAS)
