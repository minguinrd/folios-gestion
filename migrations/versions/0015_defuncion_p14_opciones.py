"""pregunta 14 de defunción: de Sí/No a 6 opciones (código 1–6)

Revision ID: 0015_defuncion_p14_opciones
Revises: 0014_datos_defuncion
Create Date: 2026-12-10 00:00:00.000000

Los Sí/No ya capturados no se pueden mapear a las 6 opciones, así que la
columna se recrea vacía (la edad y el resto del registro se conservan).
"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '0015_defuncion_p14_opciones'
down_revision = '0014_datos_defuncion'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('defuncion_datos', schema=None) as batch_op:
        batch_op.drop_column('pregunta14')
    with op.batch_alter_table('defuncion_datos', schema=None) as batch_op:
        batch_op.add_column(sa.Column('pregunta14', sa.SmallInteger(), nullable=True))
        batch_op.create_check_constraint(
            'ck_defuncion_p14', 'pregunta14 IS NULL OR (pregunta14 >= 1 AND pregunta14 <= 6)')


def downgrade():
    with op.batch_alter_table('defuncion_datos', schema=None) as batch_op:
        batch_op.drop_constraint('ck_defuncion_p14', type_='check')
        batch_op.drop_column('pregunta14')
    with op.batch_alter_table('defuncion_datos', schema=None) as batch_op:
        batch_op.add_column(sa.Column('pregunta14', sa.Boolean(), nullable=True))
