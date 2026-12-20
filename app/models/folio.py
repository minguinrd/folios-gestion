from app.extensions import db
from app.utils import utcnow

# Únicos estados válidos de un folio (el CHECK de la DB los hace cumplir).
# `nulo`, `digitado` y `escaneado` son banderas aparte, no estados.
ESTADOS_FOLIO = ('disponible', 'entregado', 'devuelto', 'perdido', 'devuelto_vacio',
                 'reservado')
# Se pueden entregar: `devuelto_vacio` volvió en blanco de un centro y cuenta
# como disponible en KPIs, filtros y Nueva entrega.
ESTADOS_ENTREGABLES = ('disponible', 'devuelto_vacio')


class Folio(db.Model):
    __tablename__ = 'folios'
    __table_args__ = (
        # Compuestos para las consultas del dashboard/reportes:
        # WHERE anioCert=? [AND estado=? [AND nulo=?]] y WHERE tipoCert_id=? [AND anioCert=?]
        db.Index('idx_folios_anio_estado', 'anioCert', 'estado', 'nulo'),
        db.Index('idx_folios_tipo_anio', 'tipoCert_id', 'anioCert'),
        db.Index('idx_folio_estado', 'estado'),
        db.UniqueConstraint('rangoId', 'folio', name='uq_folios_rangoId_folio'),
        db.UniqueConstraint('anioCert', 'tipoCert_id', 'folio',
                            name='uq_folios_anio_tipo_folio'),
        db.CheckConstraint(
            'estado IN (' + ', '.join(f"'{e}'" for e in ESTADOS_FOLIO) + ')',
            name='ck_folios_estado'),
    )

    id = db.Column(db.Integer, primary_key=True)
    rangoId = db.Column(db.Integer, nullable=False)
    anioCert = db.Column(db.Integer, nullable=False)
    tipoCert_id = db.Column(db.Integer, db.ForeignKey('tipo_certificados.id'), nullable=False)
    folio = db.Column(db.Integer, nullable=False)
    digitado = db.Column(db.Boolean, default=False)
    escaneado = db.Column(db.Boolean, default=False)
    nulo = db.Column(db.Boolean, default=False)
    estado = db.Column(db.String(20), default='disponible')
    # Memo que lo reservó (`reservado`) y con el que se entregó; tras una
    # devolución en blanco queda como historial hasta que otro memo lo reserve.
    memoId = db.Column(db.Integer, db.ForeignKey('memos.id'), nullable=True, index=True)
    createAt = db.Column(db.DateTime, default=utcnow)
    updateAt = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)

    entrega = db.relationship('EntregaFolio', backref='folio', uselist=False, lazy=True)
    devolucion = db.relationship('DevolucionFolio', backref='folio', uselist=False, lazy=True)
    defuncion = db.relationship('DefuncionDato', backref='folio', uselist=False, lazy=True)

    def __repr__(self):
        return f'<Folio {self.folio}>'

    def to_dict(self):
        return {
            'id': self.id,
            'rangoId': self.rangoId,
            'anioCert': self.anioCert,
            'tipoCert_id': self.tipoCert_id,
            'tipoCert_nombre': self.tipo_cert.name if self.tipo_cert else None,
            'folio': self.folio,
            'digitado': self.digitado,
            'escaneado': self.escaneado,
            'nulo': self.nulo,
            'estado': self.estado,
            'createAt': self.createAt.isoformat() if self.createAt else None,
            'updateAt': self.updateAt.isoformat() if self.updateAt else None,
        }
