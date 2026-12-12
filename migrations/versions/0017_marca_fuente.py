"""fuente y tamaño del texto de la app en la marca

Revision ID: 0017_marca_fuente
Revises: 0016_marca_tema
Create Date: 2026-12-12 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '0017_marca_fuente'
down_revision = '0016_marca_tema'
branch_labels = None
depends_on = None


def upgrade():
    # NULL = Fira Sans y tamaño normal (app/services/temas.py): nada cambia
    # hasta que un admin elija otra cosa en /temas.
    with op.batch_alter_table('marca_config', schema=None) as batch_op:
        batch_op.add_column(sa.Column('fuente', sa.String(length=30), nullable=True))
        batch_op.add_column(sa.Column('tamano_fuente', sa.String(length=10), nullable=True))


def downgrade():
    with op.batch_alter_table('marca_config', schema=None) as batch_op:
        batch_op.drop_column('tamano_fuente')
        batch_op.drop_column('fuente')
