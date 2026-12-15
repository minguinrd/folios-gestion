"""pregunta 14 de defunción: opción 7 «Vacía»

Revision ID: 0018_defuncion_p14_vacia
Revises: 0017_marca_fuente
Create Date: 2026-12-14 00:00:00.000000

"""
from alembic import op


# revision identifiers, used by Alembic.
revision = '0018_defuncion_p14_vacia'
down_revision = '0017_marca_fuente'
branch_labels = None
depends_on = None


def _check(maximo):
    with op.batch_alter_table('defuncion_datos', schema=None) as batch_op:
        batch_op.drop_constraint('ck_defuncion_p14', type_='check')
        batch_op.create_check_constraint(
            'ck_defuncion_p14', f'pregunta14 IS NULL OR (pregunta14 >= 1 AND pregunta14 <= {maximo})')


def upgrade():
    _check(7)


def downgrade():
    # Los «Vacía» ya capturados no caben en el CHECK anterior: vuelven a sin capturar.
    op.execute('UPDATE defuncion_datos SET pregunta14 = NULL WHERE pregunta14 = 7')
    _check(6)
