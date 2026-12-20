from app.extensions import db
from app.utils import utcnow


class DevolucionVacia(db.Model):
    """Entrega cerrada porque el folio volvió en blanco (sin llenar).

    Inmutable: copia la entrega (centro, fecha, quién recibió y quién la
    registró) al liberarla, más la fecha y el usuario de la devolución en
    blanco. La entrega se borra de `entrega_folios` para que el folio
    (`devuelto_vacio`) pueda entregarse otra vez; aquí queda el historial.
    """
    __tablename__ = 'devolucion_vacia_folios'
    __table_args__ = (
        db.Index('idx_devvacia_centroId', 'centroId'),
        db.Index('idx_devvacia_userId', 'userId'),
    )

    id = db.Column(db.Integer, primary_key=True)
    folio_id = db.Column(db.Integer, db.ForeignKey('folios.id'), nullable=False, index=True)
    centroId = db.Column(db.Integer, db.ForeignKey('centros.id'), nullable=False)
    fechaEntrega = db.Column(db.Date, nullable=False)
    recibidoPor = db.Column(db.String(120), nullable=True)
    entregadoPorId = db.Column(db.Integer, db.ForeignKey('usuarios.id'), nullable=False)
    fechaDevolucion = db.Column(db.Date, nullable=False)
    userId = db.Column(db.Integer, db.ForeignKey('usuarios.id'), nullable=False)
    # Memo con el que se había entregado (historial; None antes de 2027).
    memoId = db.Column(db.Integer, db.ForeignKey('memos.id'), nullable=True, index=True)
    created_at = db.Column(db.DateTime, default=utcnow)

    folio = db.relationship('Folio')
    memo = db.relationship('Memo')
    centro = db.relationship('Centro')
    entregado_por = db.relationship('Usuario', foreign_keys=[entregadoPorId])
    usuario = db.relationship('Usuario', foreign_keys=[userId])

    def to_dict(self):
        return {
            'id': self.id,
            'folio_id': self.folio_id,
            'folio_numero': self.folio.folio if self.folio else None,
            'centroId': self.centroId,
            'centro_nombre': self.centro.name if self.centro else None,
            'fechaEntrega': self.fechaEntrega.isoformat() if self.fechaEntrega else None,
            'recibidoPor': self.recibidoPor,
            'entregadoPorId': self.entregadoPorId,
            'fechaDevolucion': self.fechaDevolucion.isoformat() if self.fechaDevolucion else None,
            'userId': self.userId,
            'usuario_nombre': self.usuario.username if self.usuario else None,
        }
