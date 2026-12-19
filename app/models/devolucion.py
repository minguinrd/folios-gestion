from app.extensions import db
from app.utils import utcnow


class Devolucion(db.Model):
    """Encabezado de una devolución: un envío de Nueva devolución (o un grupo
    centro + fecha + responsable de una importación) con sus folios.

    Igual que Entrega: `devolucion_folios` conserva fecha y centro por folio y
    editar el encabezado los cambia en todos.
    """
    __tablename__ = 'devoluciones'
    __table_args__ = (
        db.Index('idx_devoluciones_fecha', 'fecha'),
        db.Index('idx_devoluciones_centroId', 'centroId'),
        db.Index('idx_devoluciones_userId', 'userId'),
    )

    id = db.Column(db.Integer, primary_key=True)
    fecha = db.Column(db.Date, nullable=False)
    centroId = db.Column(db.Integer, db.ForeignKey('centros.id'), nullable=False)
    userId = db.Column(db.Integer, db.ForeignKey('usuarios.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)

    centro = db.relationship('Centro')
    usuario = db.relationship('Usuario')
    folios = db.relationship('DevolucionFolio', backref='encabezado', lazy='select')

    def to_dict(self):
        return {
            'id': self.id,
            'fecha': self.fecha.isoformat() if self.fecha else None,
            'centroId': self.centroId,
            'centro_nombre': self.centro.name if self.centro else None,
            'userId': self.userId,
            'usuario_nombre': self.usuario.username if self.usuario else None,
        }
