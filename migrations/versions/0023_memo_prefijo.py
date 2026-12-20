"""prefijo del número de memorándum en la marca

Revision ID: 0023_memo_prefijo
Revises: 0022_memos
Create Date: 2026-12-20 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '0023_memo_prefijo'
down_revision = '0022_memos'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('marca_config', schema=None) as batch_op:
        batch_op.add_column(sa.Column('memo_prefijo', sa.String(length=12), nullable=True))


def downgrade():
    with op.batch_alter_table('marca_config', schema=None) as batch_op:
        batch_op.drop_column('memo_prefijo')
