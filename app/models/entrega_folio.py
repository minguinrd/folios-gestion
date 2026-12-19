from app.extensions import db
from app.utils import utcnow


class EntregaFolio(db.Model):
    __tablename__ = 'entrega_folios'
    __table_args__ = (
        db.Index('idx_entrega_folio_id', 'folio_id'),
        db.Index('idx_entrega_centroId', 'centroId'),
        db.Index('idx_entrega_userId', 'userId'),
        # Tendencia mensual del dashboard: filtro por rango de fechas.
        db.Index('idx_entrega_fecha', 'fechaEntrega'),
        db.UniqueConstraint('folio_id', name='uq_entrega_folios_folio_id'),
    )

    id = db.Column(db.Integer, primary_key=True)
    folio_id = db.Column(db.Integer, db.ForeignKey('folios.id'), nullable=False)
    # Encabezado (una fila del listado). Nullable: un respaldo anterior a
    # 0021 llega sin él y backup lo reconstruye (agrupar_sin_encabezado).
    entregaId = db.Column(db.Integer, db.ForeignKey(
        'entregas.id', name='fk_entrega_folios_entregaId'), nullable=True, index=True)
    fechaEntrega = db.Column(db.Date, nullable=False)
    centroId = db.Column(db.Integer, db.ForeignKey('centros.id'), nullable=False)
    userId = db.Column(db.Integer, db.ForeignKey('usuarios.id'), nullable=False)
    # Persona que recibe los folios en el centro. NULL en entregas previas a
    # la columna y en las importadas desde Excel.
    recibidoPor = db.Column(db.String(120), nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)

    def __repr__(self):
        return f'<EntregaFolio folio_id={self.folio_id}>'

    def to_dict(self):
        return {
            'id': self.id,
            'folio_id': self.folio_id,
            'entregaId': self.entregaId,
            'folio_numero': self.folio.folio if self.folio else None,
            'fechaEntrega': self.fechaEntrega.isoformat() if self.fechaEntrega else None,
            'centroId': self.centroId,
            'centro_nombre': self.centro.name if self.centro else None,
            'recibidoPor': self.recibidoPor,
            'userId': self.userId,
            'usuario_nombre': self.usuario.username if self.usuario else None,
        }
