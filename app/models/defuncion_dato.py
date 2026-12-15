from app.extensions import db
from app.utils import utcnow

EDAD_MIN = 0
EDAD_MAX = 130
# Edades que se aceptan al capturar/importar (el CHECK de la base queda más
# amplio para no invalidar lo ya guardado).
EDAD_CAPTURA_MIN = 10
EDAD_CAPTURA_MAX = 49

# Pregunta 14 (relación de la muerte con el embarazo): código guardado → texto.
P14_OPCIONES = {
    1: 'El Embarazo',
    2: 'El Parto',
    3: 'Puerperio (0 a 42 días después del parto o aborto)',
    4: 'Los 43 días a 11 meses después del parto o aborto',
    5: 'No estuvo embarazada durante los 11 meses previos a la muerte',
    6: 'Ignorado',
    7: 'Vacía',
}

# Pregunta 22 (manera de la muerte): código guardado → texto. NULL en la base
# = registro capturado antes de existir la pregunta (pendiente de completar).
P22_OPCIONES = {
    1: 'Accidente de trabajo',
    2: 'Accidente de tránsito',
    3: 'Otro tipo de accidente',
    4: 'Homicidio',
    5: 'Suicidio',
    6: 'No Violenta',
    7: 'Indeterminado',
    8: 'Se ignora',
    9: 'Vacía',
}


class DefuncionDato(db.Model):
    """Datos transcritos del certificado de defunción (1:1 con el folio).

    Solo para folios de tipos con `captura_defuncion`. Campos NULL = aún no
    capturado; al guardar se exigen todos (app/services/defunciones.py).
    """
    __tablename__ = 'defuncion_datos'
    __table_args__ = (
        db.CheckConstraint(
            f'edad IS NULL OR (edad >= {EDAD_MIN} AND edad <= {EDAD_MAX})',
            name='ck_defuncion_edad'),
        db.CheckConstraint(
            f'pregunta14 IS NULL OR (pregunta14 >= 1 AND pregunta14 <= {len(P14_OPCIONES)})',
            name='ck_defuncion_p14'),
        db.CheckConstraint(
            f'pregunta22 IS NULL OR (pregunta22 >= 1 AND pregunta22 <= {len(P22_OPCIONES)})',
            name='ck_defuncion_p22'),
    )

    id = db.Column(db.Integer, primary_key=True)
    folio_id = db.Column(db.Integer, db.ForeignKey('folios.id'), nullable=False, unique=True)
    edad = db.Column(db.SmallInteger)
    pregunta14 = db.Column(db.SmallInteger)  # código 1–7, ver P14_OPCIONES
    pregunta22 = db.Column(db.SmallInteger)  # código 1–9, ver P22_OPCIONES
    # Último usuario que guardó (el historial completo está en audit_logs).
    user_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'), nullable=False, index=True)
    createAt = db.Column(db.DateTime, default=utcnow)
    updateAt = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)

    usuario = db.relationship('Usuario')

    @property
    def pregunta14_texto(self):
        return P14_OPCIONES.get(self.pregunta14)

    @property
    def pregunta22_texto(self):
        return P22_OPCIONES.get(self.pregunta22)

    def __repr__(self):
        return f'<DefuncionDato folio={self.folio_id}>'
