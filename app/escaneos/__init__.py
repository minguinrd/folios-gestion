from datetime import date

from flask import Blueprint, current_app, jsonify, render_template
from flask_login import current_user

from app.decorators import permiso_requerido
from app.escaneos.forms import EscaneoForm
from app import request_wants_json
from app.extensions import db, limiter
from app.models.folio import Folio
from app.models.tipo_certificado import TipoCertificado
from app.services.escaneos import (MAX_ARCHIVOS_POR_PETICION, MAX_ARCHIVOS_POR_SUBIDA,
                                   guardar_y_matchear)

escaneos_bp = Blueprint('escaneos', __name__, url_prefix='/escaneos')


@escaneos_bp.route('/subir', methods=['GET', 'POST'])
# Una subida de 2000 JPG son decenas de peticiones: el límite global
# (300/hora) la cortaría a la mitad. Ajustable por env (ESCANEOS_RATELIMIT).
@limiter.limit(lambda: current_app.config['ESCANEOS_RATELIMIT'], methods=['POST'])
# hacia='dashboard' (default): el blueprint no tiene index a donde redirigir.
@permiso_requerido('escaneos.subir')
def subir():
    form = EscaneoForm()
    # choices ANTES de validar: SelectField valida contra ellas.
    anios = [fila[0] for fila in
             db.session.query(Folio.anioCert).distinct()
             .order_by(Folio.anioCert.desc()).all()]
    form.anio.choices = [(a, str(a)) for a in anios]
    if not form.is_submitted() and date.today().year in anios:
        # Como los listados: el año en curso, no el más alto (folios del año
        # siguiente recibidos por adelantado no deben cambiar el default).
        form.anio.data = date.today().year
    # Todos los tipos (también inactivos): un folio viejo puede ser de un tipo
    # ya desactivado y su escaneo debe poder subirse igual.
    tipos = TipoCertificado.query.order_by(TipoCertificado.name).all()
    form.tipo.choices = [(t.id, t.name) for t in tipos]

    reporte = None
    if form.validate_on_submit():
        reporte = guardar_y_matchear(form.archivos.data, form.anio.data,
                                     form.tipo.data, current_user.id)
        if request_wants_json():
            return jsonify(reporte)
    elif form.is_submitted() and request_wants_json():
        primero = next((e for lista in form.errors.values() for e in lista),
                       'Solicitud no válida.')
        return jsonify(error=primero), 400
    return render_template('escaneos/subir.html', form=form, anios=anios,
                           tipos=tipos, reporte=reporte,
                           max_archivos=MAX_ARCHIVOS_POR_SUBIDA,
                           max_peticion=MAX_ARCHIVOS_POR_PETICION)
