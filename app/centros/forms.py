from flask_wtf import FlaskForm
from wtforms import BooleanField, StringField, SubmitField
from wtforms.validators import DataRequired, Length


class CentroForm(FlaskForm):
    name = StringField('Nombre', validators=[
        DataRequired(message='Este campo es obligatorio.'),
        Length(min=3, max=255, message='Debe tener entre 3 y 255 caracteres.'),
    ])
    telefono = StringField('Teléfono', validators=[
        Length(max=50, message='No puede superar 50 caracteres.'),
    ])
    direccion = StringField('Dirección', validators=[
        Length(max=255, message='No puede superar 255 caracteres.'),
    ])
    # Reactivación: delete solo desactiva; edit es la única forma de volver.
    activo = BooleanField('Activo', default=True)
    submit = SubmitField('Guardar')
