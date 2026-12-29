"""foto de perfil del usuario

Revision ID: 0025_usuario_foto
Revises: 0024_entrega_memo
Create Date: 2026-12-28 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql


# revision identifiers, used by Alembic.
revision = '0025_usuario_foto'
down_revision = '0024_entrega_memo'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('usuarios', schema=None) as batch_op:
        batch_op.add_column(sa.Column(
            'foto', sa.LargeBinary().with_variant(mysql.LONGBLOB(), 'mysql'), nullable=True))
        batch_op.add_column(sa.Column('foto_mime', sa.String(length=50), nullable=True))


def downgrade():
    with op.batch_alter_table('usuarios', schema=None) as batch_op:
        batch_op.drop_column('foto_mime')
        batch_op.drop_column('foto')
