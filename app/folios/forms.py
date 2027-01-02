from flask_wtf import FlaskForm
from wtforms import SelectField, SubmitField, TextAreaField
from wtforms.validators import DataRequired, Length


class TransferirFolioForm(FlaskForm):
    centroDestino = SelectField('Centro destino', validators=[
        DataRequired(message='Seleccione el centro destino.'),
    ], coerce=int, choices=[])
    motivo = TextAreaField('Motivo', validators=[
        DataRequired(message='Indique el motivo de la transferencia.'),
        Length(max=500, message='Máximo 500 caracteres.'),
    ])
    submit = SubmitField('Transferir')


class ComentarioFolioForm(FlaskForm):
    texto = TextAreaField('Comentario', validators=[
        DataRequired(message='Escriba un comentario.'),
        Length(max=1000, message='Máximo 1000 caracteres.'),
    ])
    submit = SubmitField('Añadir comentario')
