from flask import url_for
from app.extensions import db
from app.models.marca import IMAGEN
from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import UserMixin
from app.utils import utcnow


class Usuario(UserMixin, db.Model):
    __tablename__ = 'usuarios'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255))
    username = db.Column(db.String(50), unique=True, nullable=False)
    email = db.Column(db.String(100), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    rol = db.Column(db.String(20), nullable=False, default='operador')
    activo = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=utcnow)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)
    # Latido de presencia (UTC naive): lo escribe /api/en-linea cada ~30 s por
    # pestaña abierta. Sin onupdate de updated_at: no es una edición del usuario.
    ultima_actividad = db.Column(db.DateTime, nullable=True)
    # deferred: load_user corre en cada petición y no debe traer el BLOB.
    # Para saber si hay foto se mira foto_mime.
    foto = db.deferred(db.Column(IMAGEN))
    foto_mime = db.Column(db.String(50))

    recepciones = db.relationship('RecepcionFolio', backref='usuario', lazy=True)
    entregas = db.relationship('EntregaFolio', backref='usuario', lazy=True)
    devoluciones = db.relationship('DevolucionFolio', backref='usuario', lazy=True)
    audit_logs = db.relationship('AuditLog', backref='usuario', lazy=True)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def foto_url(self):
        """URL de su foto, o None si no tiene. `v` cambia al editar el usuario:
        la caché del navegador no se queda con la foto anterior."""
        if not self.foto_mime:
            return None
        v = self.updated_at.strftime('%Y%m%d%H%M%S') if self.updated_at else 0
        return url_for('perfil.foto', id=self.id, v=v)

    def is_admin(self):
        return self.rol == 'admin'

    def is_operador(self):
        return self.rol == 'operador'

    def is_lectura(self):
        return self.rol == 'lectura'

    def can_edit(self):
        return self.rol in ('admin', 'operador')

    def __repr__(self):
        return f'<Usuario {self.username}>'
