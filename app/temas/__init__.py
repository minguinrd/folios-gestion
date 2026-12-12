"""Módulo admin de temas: paleta de colores y fuente de toda la app (app/services/temas.py)."""

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user
from flask_wtf import FlaskForm
from wtforms import RadioField
from wtforms.validators import InputRequired

from app.decorators import admin_required
from app.extensions import db
from app.models.marca import get_marca
from app.services.audit import log_audit
from app.services.temas import FUENTES, TAMANOS, TEMAS, fuente, tamano, tema

temas_bp = Blueprint('temas', __name__, url_prefix='/temas')


class TemaForm(FlaskForm):
    tema = RadioField('Tema', choices=[(c, t['nombre']) for c, t in TEMAS.items()],
                      validators=[InputRequired(message='Elija un tema.')])


class FuenteForm(FlaskForm):
    fuente = RadioField('Fuente', choices=[(c, f['nombre']) for c, f in FUENTES.items()],
                        validators=[InputRequired(message='Elija una fuente.')])
    tamano = RadioField('Tamaño del texto', choices=[(c, t['nombre']) for c, t in TAMANOS.items()],
                        validators=[InputRequired(message='Elija un tamaño.')])


def _pagina(cfg, form=None, form_fuente=None, pestana='colores'):
    form = form or TemaForm(formdata=None, tema=tema(cfg.tema)['clave'])
    # prefix: dos formularios en la misma página no repiten ids (csrf_token).
    form_fuente = form_fuente or FuenteForm(
        formdata=None, prefix='fuentes',
        fuente=fuente(cfg.fuente)['clave'], tamano=tamano(cfg.tamano_fuente)['clave'])
    return render_template('temas/index.html', form=form, temas=TEMAS,
                           form_fuente=form_fuente, fuentes=FUENTES, tamanos=TAMANOS,
                           pestana=pestana)


@temas_bp.route('/', methods=['GET', 'POST'])
@admin_required
def index():
    cfg = get_marca()
    if request.method == 'GET':
        pestana = 'fuentes' if request.args.get('pestana') == 'fuentes' else 'colores'
        return _pagina(cfg, pestana=pestana)
    form = TemaForm()
    if not form.validate_on_submit():
        return _pagina(cfg, form=form)
    anterior = tema(cfg.tema)['clave']
    if form.tema.data != anterior:
        cfg.tema = form.tema.data
        log_audit(current_user.id, 'UPDATE', 'marca_config', cfg.id,
                  {'tema': anterior}, {'tema': form.tema.data})
        db.session.commit()
    flash(f'Tema «{TEMAS[form.tema.data]["nombre"]}» aplicado a toda la aplicación.', 'success')
    return redirect(url_for('temas.index'))


@temas_bp.route('/fuentes', methods=['POST'])
@admin_required
def fuentes():
    cfg = get_marca()
    form = FuenteForm(prefix='fuentes')
    if not form.validate_on_submit():
        return _pagina(cfg, form_fuente=form, pestana='fuentes')
    antes = {'fuente': fuente(cfg.fuente)['clave'], 'tamano_fuente': tamano(cfg.tamano_fuente)['clave']}
    despues = {'fuente': form.fuente.data, 'tamano_fuente': form.tamano.data}
    if despues != antes:
        cfg.fuente, cfg.tamano_fuente = despues['fuente'], despues['tamano_fuente']
        log_audit(current_user.id, 'UPDATE', 'marca_config', cfg.id, antes, despues)
        db.session.commit()
    flash(f'Fuente «{FUENTES[form.fuente.data]["nombre"]}» en tamaño '
          f'«{TAMANOS[form.tamano.data]["nombre"].lower()}» aplicada a toda la aplicación.', 'success')
    return redirect(url_for('temas.index', pestana='fuentes'))
