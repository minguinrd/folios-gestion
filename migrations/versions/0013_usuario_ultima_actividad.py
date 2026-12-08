"""latido de presencia de usuarios (contador en línea)

Revision ID: 0013_usuario_ultima_actividad
Revises: 0012_entrega_recibido_por
Create Date: 2026-12-07 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '0013_usuario_ultima_actividad'
down_revision = '0012_entrega_recibido_por'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('usuarios', schema=None) as batch_op:
        batch_op.add_column(sa.Column('ultima_actividad', sa.DateTime(), nullable=True))


def downgrade():
    with op.batch_alter_table('usuarios', schema=None) as batch_op:
        batch_op.drop_column('ultima_actividad')
