from flask_wtf import FlaskForm
from flask_wtf.file import FileRequired, MultipleFileField
from wtforms import SelectField, SubmitField
from wtforms.validators import DataRequired, ValidationError

from app.services.escaneos import MAX_ARCHIVOS_POR_PETICION


class EscaneoForm(FlaskForm):
    anio = SelectField('Año', coerce=int, validators=[
        DataRequired(message='Seleccione un año.'),
    ])
    # El tipo identifica al folio junto con año y número: sin él un escaneo
    # marcaba los folios de todos los tipos con ese número.
    tipo = SelectField('Tipo de certificado', coerce=int, validators=[
        DataRequired(message='Seleccione un tipo de certificado.'),
    ])
    # Sin FileAllowed a propósito: un solo no-JPG no debe rechazar el lote
    # entero (la spec exige "archivo no-jpg → rechazado con mensaje, continúa
    # con el resto"). El gate de nombre es NOMBRE_RE en app/services/escaneos.py:
    # los inválidos no se escriben en disco y se reportan uno a uno.
    archivos = MultipleFileField('Archivos JPG', validators=[
        FileRequired(message='Seleccione al menos un archivo.'),
    ])
    submit = SubmitField('Subir escaneos')

    def validate_archivos(self, field):
        # El cargador por lotes del navegador nunca supera este tope; si llega
        # más es un envío directo (sin JS) que reventaría el límite del request.
        if len(field.data or []) > MAX_ARCHIVOS_POR_PETICION:
            raise ValidationError(
                f'Máximo {MAX_ARCHIVOS_POR_PETICION} archivos por envío. '
                'Active JavaScript para subir más de a lotes.')
