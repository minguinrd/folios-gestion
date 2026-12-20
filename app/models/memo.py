import re

from app.extensions import db
from app.utils import utcnow

# PREFIJO-AAAA-NNNN: PREFIJO = abreviatura de la institución (Marca, por
# defecto DPSS1), AAAA = año del memo, NNNN = secuencia de 4 dígitos que
# reinicia cada año. Un número anulado no se reutiliza (la fila queda).
MEMO_RE = re.compile(r'^([A-Z0-9]{2,12})-(\d{4})-(\d{4})$')


def prefijo_memo():
    """Prefijo vigente del número de memorándum (Marca → memo_prefijo)."""
    from app.models.marca import MEMO_PREFIJO_DEFECTO, get_marca
    return (get_marca().memo_prefijo or '').strip() or MEMO_PREFIJO_DEFECTO


# Desde este año de certificado, un folio solo se entrega si está reservado en
# un memorándum (estado `reservado`). Los años anteriores siguen como antes.
ANIO_CON_MEMO = 2027


class Memo(db.Model):
    """Memorándum de entrega: aparta folios del stock para UN centro.

    Hoy el número lo asigna Bioestadística y llega por el Excel de reservados;
    los folios apuntan al memo con `folios.memoId` y lo conservan al
    entregarse. Anular devuelve los reservados a `disponible`.
    """
    __tablename__ = 'memos'
    __table_args__ = (
        db.Index('idx_memos_centroId', 'centroId'),
        db.Index('idx_memos_userId', 'userId'),
    )

    id = db.Column(db.Integer, primary_key=True)
    numero = db.Column(db.String(20), nullable=False, unique=True)
    anio = db.Column(db.Integer, nullable=False)
    secuencia = db.Column(db.Integer, nullable=False)
    fecha = db.Column(db.Date, nullable=False)
    centroId = db.Column(db.Integer, db.ForeignKey('centros.id'), nullable=False)
    # Quien hizo el memo en Bioestadística (texto del Excel, no es un usuario de aquí).
    elaboradoPor = db.Column(db.String(120), nullable=True)
    # Quien lo importó en este sistema.
    userId = db.Column(db.Integer, db.ForeignKey('usuarios.id'), nullable=False)
    anulado = db.Column(db.Boolean, nullable=False, default=False)
    anuladoAt = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow)

    centro = db.relationship('Centro')
    usuario = db.relationship('Usuario')
    folios = db.relationship('Folio', backref='memo', lazy='select')

    def to_dict(self):
        return {
            'id': self.id,
            'numero': self.numero,
            'fecha': self.fecha.isoformat() if self.fecha else None,
            'centroId': self.centroId,
            'centro_nombre': self.centro.name if self.centro else None,
            'elaboradoPor': self.elaboradoPor,
            'userId': self.userId,
            'anulado': self.anulado,
        }
