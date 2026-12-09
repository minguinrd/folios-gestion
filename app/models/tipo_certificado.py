from app.extensions import db
from app.utils import utcnow


class TipoCertificado(db.Model):
    __tablename__ = 'tipo_certificados'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), unique=True, nullable=False)
    descripcion = db.Column(db.Text)
    color = db.Column(db.String(7), default='info')
    activo = db.Column(db.Boolean, default=True)
    # Habilita la captura de edad/pregunta 14 (módulo Datos de defunción).
    captura_defuncion = db.Column('capturaDefuncion', db.Boolean, nullable=False,
                                  default=False, server_default=db.false())
    created_at = db.Column(db.DateTime, default=utcnow)

    recepciones = db.relationship('RecepcionFolio', backref='tipo_cert', lazy=True)
    folios = db.relationship('Folio', backref='tipo_cert', lazy=True)

    def __repr__(self):
        return f'<TipoCertificado {self.name}>'

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'descripcion': self.descripcion,
            'color': self.color,
            'activo': self.activo,
            'captura_defuncion': self.captura_defuncion,
        }
