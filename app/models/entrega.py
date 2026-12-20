from app.extensions import db
from app.utils import utcnow


class Entrega(db.Model):
    """Encabezado de una entrega: un envío de Nueva entrega (o un grupo
    centro + fecha + responsable de una importación) con sus folios.

    `entrega_folios` sigue teniendo un registro por folio con fecha, centro y
    recibió propios (los leen reportes, dashboard, inspecciones…); editar el
    encabezado los cambia en todos sus folios. Una transferencia cambia solo
    el centro del folio, no el del encabezado.
    """
    __tablename__ = 'entregas'
    __table_args__ = (
        db.Index('idx_entregas_fecha', 'fecha'),
        db.Index('idx_entregas_centroId', 'centroId'),
        db.Index('idx_entregas_userId', 'userId'),
        db.Index('idx_entregas_memoId', 'memoId'),
    )

    id = db.Column(db.Integer, primary_key=True)
    fecha = db.Column(db.Date, nullable=False)
    centroId = db.Column(db.Integer, db.ForeignKey('centros.id'), nullable=False)
    recibidoPor = db.Column(db.String(120), nullable=True)
    userId = db.Column(db.Integer, db.ForeignKey('usuarios.id'), nullable=False)
    # Memo que se entregó (desde 2027): sus folios son los del memo y se
    # agregan/quitan editando el memo. None = entrega sin memo (años anteriores).
    memoId = db.Column(db.Integer, db.ForeignKey('memos.id'), nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)

    centro = db.relationship('Centro')
    usuario = db.relationship('Usuario')
    memo = db.relationship('Memo')
    folios = db.relationship('EntregaFolio', backref='encabezado', lazy='select')

    def to_dict(self):
        return {
            'id': self.id,
            'fecha': self.fecha.isoformat() if self.fecha else None,
            'centroId': self.centroId,
            'centro_nombre': self.centro.name if self.centro else None,
            'recibidoPor': self.recibidoPor,
            'userId': self.userId,
            'usuario_nombre': self.usuario.username if self.usuario else None,
            'memoId': self.memoId,
        }
