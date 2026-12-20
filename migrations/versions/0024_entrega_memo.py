"""entrega ligada a su memorándum

Revision ID: 0024_entrega_memo
Revises: 0023_memo_prefijo
Create Date: 2026-12-20 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '0024_entrega_memo'
down_revision = '0023_memo_prefijo'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('entregas', schema=None) as batch_op:
        batch_op.add_column(sa.Column('memoId', sa.Integer(), nullable=True))
        batch_op.create_index('idx_entregas_memoId', ['memoId'], unique=False)
        batch_op.create_foreign_key('fk_entregas_memoId', 'memos', ['memoId'], ['id'])


def downgrade():
    # Sin drop_index: MariaDB no suelta un índice que respalda una FK (errno 1553).
    with op.batch_alter_table('entregas', schema=None) as batch_op:
        batch_op.drop_constraint('fk_entregas_memoId', type_='foreignkey')
        batch_op.drop_column('memoId')
