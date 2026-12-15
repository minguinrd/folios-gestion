"""defunción: pregunta 22 (manera de la muerte), nullable

Revision ID: 0019_defuncion_p22
Revises: 0018_defuncion_p14_vacia
Create Date: 2026-12-15 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '0019_defuncion_p22'
down_revision = '0018_defuncion_p14_vacia'
branch_labels = None
depends_on = None


def upgrade():
    # NULL: los registros existentes quedan sin P22 hasta que se editen.
    with op.batch_alter_table('defuncion_datos', schema=None) as batch_op:
        batch_op.add_column(sa.Column('pregunta22', sa.SmallInteger(), nullable=True))
        batch_op.create_check_constraint(
            'ck_defuncion_p22', 'pregunta22 IS NULL OR (pregunta22 >= 1 AND pregunta22 <= 9)')


def downgrade():
    with op.batch_alter_table('defuncion_datos', schema=None) as batch_op:
        batch_op.drop_constraint('ck_defuncion_p22', type_='check')
        batch_op.drop_column('pregunta22')
