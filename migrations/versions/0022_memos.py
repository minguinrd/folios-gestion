"""memorándums de entrega y estado reservado

Revision ID: 0022_memos
Revises: 0021_encabezados
Create Date: 2026-12-20 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '0022_memos'
down_revision = '0021_encabezados'
branch_labels = None
depends_on = None


def _check(estados):
    with op.batch_alter_table('folios', schema=None) as batch_op:
        batch_op.drop_constraint('ck_folios_estado', type_='check')
        batch_op.create_check_constraint(
            'ck_folios_estado',
            'estado IN (' + ', '.join(f"'{e}'" for e in estados) + ')')


def upgrade():
    op.create_table(
        'memos',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('numero', sa.String(length=20), nullable=False),
        sa.Column('anio', sa.Integer(), nullable=False),
        sa.Column('secuencia', sa.Integer(), nullable=False),
        sa.Column('fecha', sa.Date(), nullable=False),
        sa.Column('centroId', sa.Integer(), nullable=False),
        sa.Column('elaboradoPor', sa.String(length=120), nullable=True),
        sa.Column('userId', sa.Integer(), nullable=False),
        sa.Column('anulado', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('anuladoAt', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['centroId'], ['centros.id'], ),
        sa.ForeignKeyConstraint(['userId'], ['usuarios.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('numero'),
    )
    op.create_index('idx_memos_centroId', 'memos', ['centroId'], unique=False)
    op.create_index('idx_memos_userId', 'memos', ['userId'], unique=False)
    with op.batch_alter_table('folios', schema=None) as batch_op:
        batch_op.add_column(sa.Column('memoId', sa.Integer(), nullable=True))
        batch_op.create_index(batch_op.f('ix_folios_memoId'), ['memoId'], unique=False)
        batch_op.create_foreign_key('fk_folios_memoId', 'memos', ['memoId'], ['id'])
    with op.batch_alter_table('devolucion_vacia_folios', schema=None) as batch_op:
        batch_op.add_column(sa.Column('memoId', sa.Integer(), nullable=True))
        batch_op.create_index(batch_op.f('ix_devolucion_vacia_folios_memoId'),
                              ['memoId'], unique=False)
        batch_op.create_foreign_key('fk_devvacia_memoId', 'memos', ['memoId'], ['id'])
    _check(('disponible', 'entregado', 'devuelto', 'perdido', 'devuelto_vacio', 'reservado'))


def downgrade():
    # Sin el estado nuevo, un reservado vuelve al stock.
    op.execute("UPDATE folios SET estado = 'disponible' WHERE estado = 'reservado'")
    _check(('disponible', 'entregado', 'devuelto', 'perdido', 'devuelto_vacio'))
    # Sin drop_index: MariaDB no suelta un índice que respalda una FK (errno 1553).
    with op.batch_alter_table('devolucion_vacia_folios', schema=None) as batch_op:
        batch_op.drop_constraint('fk_devvacia_memoId', type_='foreignkey')
        batch_op.drop_column('memoId')
    with op.batch_alter_table('folios', schema=None) as batch_op:
        batch_op.drop_constraint('fk_folios_memoId', type_='foreignkey')
        batch_op.drop_column('memoId')
    op.drop_table('memos')
