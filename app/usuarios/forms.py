from wtforms import PasswordField, SelectField, BooleanField, SubmitField
from wtforms.validators import DataRequired, Length, Optional

from app.auth.forms import DatosUsuarioForm, RegistroForm

ROLES = [('operador', 'Operador'), ('admin', 'Administrador'), ('lectura', 'Lectura')]


class UsuarioForm(RegistroForm):
    rol = SelectField('Rol', choices=ROLES,
                      validators=[DataRequired(message='Seleccione un rol.')])
    submit = SubmitField('Guardar')


class UsuarioEditForm(DatosUsuarioForm):
    password = PasswordField('Nueva contraseña (dejar vacío para mantener)', validators=[
        Optional(),
        Length(min=6, message='Debe tener al menos 6 caracteres.'),
    ])
    rol = SelectField('Rol', choices=ROLES,
                      validators=[DataRequired(message='Seleccione un rol.')])
    activo = BooleanField('Activo')
    submit = SubmitField('Guardar')
