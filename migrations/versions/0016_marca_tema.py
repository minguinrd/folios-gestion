"""tema (paleta de colores) de la app en la marca

Revision ID: 0016_marca_tema
Revises: 0015_defuncion_p14_opciones
Create Date: 2026-12-12 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '0016_marca_tema'
down_revision = '0015_defuncion_p14_opciones'
branch_labels = None
depends_on = None


def upgrade():
    # NULL = tema por defecto (app/services/temas.py): nada cambia hasta que
    # un admin elija otro.
    with op.batch_alter_table('marca_config', schema=None) as batch_op:
        batch_op.add_column(sa.Column('tema', sa.String(length=30), nullable=True))


def downgrade():
    with op.batch_alter_table('marca_config', schema=None) as batch_op:
        batch_op.drop_column('tema')
