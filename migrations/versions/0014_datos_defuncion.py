"""datos de defunción: tabla defuncion_datos + bandera capturaDefuncion por tipo

Revision ID: 0014_datos_defuncion
Revises: 0013_usuario_ultima_actividad
Create Date: 2026-12-09 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '0014_datos_defuncion'
down_revision = '0013_usuario_ultima_actividad'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('tipo_certificados', schema=None) as batch_op:
        batch_op.add_column(sa.Column('capturaDefuncion', sa.Boolean(), nullable=False,
                                      server_default=sa.false()))

    op.create_table(
        'defuncion_datos',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('folio_id', sa.Integer(), nullable=False),
        sa.Column('edad', sa.SmallInteger(), nullable=True),
        sa.Column('pregunta14', sa.Boolean(), nullable=True),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('createAt', sa.DateTime(), nullable=True),
        sa.Column('updateAt', sa.DateTime(), nullable=True),
        sa.CheckConstraint('edad IS NULL OR (edad >= 0 AND edad <= 130)',
                           name='ck_defuncion_edad'),
        sa.ForeignKeyConstraint(['folio_id'], ['folios.id']),
        sa.ForeignKeyConstraint(['user_id'], ['usuarios.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('folio_id'),
    )
    with op.batch_alter_table('defuncion_datos', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_defuncion_datos_user_id'), ['user_id'], unique=False)

    # Solo el tipo llamado exactamente "Defunciones" (no "Defunciones Fetales").
    op.execute("UPDATE tipo_certificados SET capturaDefuncion = 1 WHERE name = 'Defunciones'")


def downgrade():
    # drop_table se lleva sus índices; dropear antes ix_…_user_id falla en
    # MariaDB (errno 1553: lo exige el FK de user_id).
    op.drop_table('defuncion_datos')
    with op.batch_alter_table('tipo_certificados', schema=None) as batch_op:
        batch_op.drop_column('capturaDefuncion')
