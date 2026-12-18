"""estado devuelto_vacio e historial de entregas devueltas en blanco

Revision ID: 0020_devuelto_vacio
Revises: 0019_defuncion_p22
Create Date: 2026-12-18 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '0020_devuelto_vacio'
down_revision = '0019_defuncion_p22'
branch_labels = None
depends_on = None


def _check(estados):
    with op.batch_alter_table('folios', schema=None) as batch_op:
        batch_op.drop_constraint('ck_folios_estado', type_='check')
        batch_op.create_check_constraint(
            'ck_folios_estado',
            'estado IN (' + ', '.join(f"'{e}'" for e in estados) + ')')


def upgrade():
    _check(('disponible', 'entregado', 'devuelto', 'perdido', 'devuelto_vacio'))
    op.create_table(
        'devolucion_vacia_folios',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('folio_id', sa.Integer(), nullable=False),
        sa.Column('centroId', sa.Integer(), nullable=False),
        sa.Column('fechaEntrega', sa.Date(), nullable=False),
        sa.Column('recibidoPor', sa.String(length=120), nullable=True),
        sa.Column('entregadoPorId', sa.Integer(), nullable=False),
        sa.Column('fechaDevolucion', sa.Date(), nullable=False),
        sa.Column('userId', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['folio_id'], ['folios.id'], ),
        sa.ForeignKeyConstraint(['centroId'], ['centros.id'], ),
        sa.ForeignKeyConstraint(['entregadoPorId'], ['usuarios.id'], ),
        sa.ForeignKeyConstraint(['userId'], ['usuarios.id'], ),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_devolucion_vacia_folios_folio_id'),
                    'devolucion_vacia_folios', ['folio_id'], unique=False)
    op.create_index('idx_devvacia_centroId',
                    'devolucion_vacia_folios', ['centroId'], unique=False)
    op.create_index('idx_devvacia_userId',
                    'devolucion_vacia_folios', ['userId'], unique=False)


def downgrade():
    # Sin drop_index: MariaDB no suelta un índice que respalda una FK
    # (errno 1553); DROP TABLE se lleva los índices.
    op.drop_table('devolucion_vacia_folios')
    # El estado anterior no existía: esos folios vuelven a disponible.
    op.execute("UPDATE folios SET estado = 'disponible' WHERE estado = 'devuelto_vacio'")
    _check(('disponible', 'entregado', 'devuelto', 'perdido'))
