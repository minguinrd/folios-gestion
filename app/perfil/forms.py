from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, FileField
from wtforms import PasswordField, StringField, SubmitField
from wtforms.validators import DataRequired, EqualTo, Length, Optional

from app.models.marca import EXTENSIONES_PERMITIDAS


class PerfilForm(FlaskForm):
    name = StringField('Nombre completo', validators=[
        DataRequired(message='Este campo es obligatorio.'),
        Length(min=3, max=255, message='Debe tener entre 3 y 255 caracteres.'),
    ])
    foto = FileField('Foto de perfil', validators=[
        Optional(),
        FileAllowed(list(EXTENSIONES_PERMITIDAS), message='Foto: solo archivos PNG, JPG o WEBP.'),
    ])
    submit = SubmitField('Guardar')


class ContrasenaForm(FlaskForm):
    actual = PasswordField('Contraseña actual', validators=[
        DataRequired(message='Este campo es obligatorio.'),
    ])
    password = PasswordField('Nueva contraseña', validators=[
        DataRequired(message='Este campo es obligatorio.'),
        Length(min=6, message='Debe tener al menos 6 caracteres.'),
    ])
    confirm_password = PasswordField('Confirmar contraseña', validators=[
        DataRequired(message='Este campo es obligatorio.'),
        EqualTo('password', message='Las contraseñas no coinciden.'),
    ])
    submit = SubmitField('Cambiar contraseña')
