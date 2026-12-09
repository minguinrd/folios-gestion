from app.extensions import db
from app.utils import utcnow

EDAD_MIN = 0
EDAD_MAX = 130


class DefuncionDato(db.Model):
    """Datos transcritos del certificado de defunción (1:1 con el folio).

    Solo para folios de tipos con `captura_defuncion`. Campos NULL = aún no
    capturado; al guardar se exigen ambos (app/services/defunciones.py).
    """
    __tablename__ = 'defuncion_datos'
    __table_args__ = (
        db.CheckConstraint(
            f'edad IS NULL OR (edad >= {EDAD_MIN} AND edad <= {EDAD_MAX})',
            name='ck_defuncion_edad'),
    )

    id = db.Column(db.Integer, primary_key=True)
    folio_id = db.Column(db.Integer, db.ForeignKey('folios.id'), nullable=False, unique=True)
    edad = db.Column(db.SmallInteger)
    pregunta14 = db.Column(db.Boolean)
    # Último usuario que guardó (el historial completo está en audit_logs).
    user_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'), nullable=False, index=True)
    createAt = db.Column(db.DateTime, default=utcnow)
    updateAt = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)

    usuario = db.relationship('Usuario')

    def __repr__(self):
        return f'<DefuncionDato folio={self.folio_id}>'
