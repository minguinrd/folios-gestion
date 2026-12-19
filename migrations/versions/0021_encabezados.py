"""encabezados de entrega y devolución (una fila del listado = un envío)

Revision ID: 0021_encabezados
Revises: 0020_devuelto_vacio
Create Date: 2026-12-18 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '0021_encabezados'
down_revision = '0020_devuelto_vacio'
branch_labels = None
depends_on = None

# (tabla encabezado, tabla por folio, FK, columna de fecha, claves de agrupación extra)
GRUPOS = (
    ('entregas', 'entrega_folios', 'entregaId', 'fechaEntrega', ('recibidoPor',)),
    ('devoluciones', 'devolucion_folios', 'devolucionId', 'fechaDevolucion', ()),
)


def _encabezado(nombre, extra):
    op.create_table(
        nombre,
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('fecha', sa.Date(), nullable=False),
        sa.Column('centroId', sa.Integer(), nullable=False),
        *extra,
        sa.Column('userId', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['centroId'], ['centros.id'], ),
        sa.ForeignKeyConstraint(['userId'], ['usuarios.id'], ),
        sa.PrimaryKeyConstraint('id'),
    )
    for col in ('fecha', 'centroId', 'userId'):
        op.create_index(f'idx_{nombre}_{col}', nombre, [col], unique=False)


def agrupar(bind):
    """Un encabezado por (fecha, centro, responsable[, recibió]) de los
    registros sin encabezado. Copia en app/services/movimientos.py
    (agrupar_sin_encabezado), usada al restaurar respaldos anteriores."""
    for enc, det, fk, fecha, extra in GRUPOS:
        cols = ['centroId', 'userId', *extra]
        tope = bind.execute(sa.text(f'SELECT COALESCE(MAX(id), 0) FROM {enc}')).scalar()
        bind.execute(sa.text(
            f'INSERT INTO {enc} (fecha, {", ".join(cols)}, created_at, updated_at) '
            f'SELECT {fecha}, {", ".join(cols)}, MIN(created_at), MAX(updated_at) '
            f'FROM {det} WHERE {fk} IS NULL GROUP BY {fecha}, {", ".join(cols)}'))
        iguales = ' AND '.join(
            [f'e.fecha = {det}.{fecha}', f'e.centroId = {det}.centroId', f'e.userId = {det}.userId']
            + [f'(e.{c} = {det}.{c} OR (e.{c} IS NULL AND {det}.{c} IS NULL))' for c in extra])
        bind.execute(sa.text(
            f'UPDATE {det} SET {fk} = (SELECT MIN(e.id) FROM {enc} e '
            f'WHERE e.id > :tope AND {iguales}) WHERE {fk} IS NULL'), {'tope': tope})


def upgrade():
    _encabezado('entregas', [sa.Column('recibidoPor', sa.String(length=120), nullable=True)])
    _encabezado('devoluciones', [])
    for enc, det, fk, _, _ in GRUPOS:
        op.add_column(det, sa.Column(fk, sa.Integer(), nullable=True))
        op.create_index(op.f(f'ix_{det}_{fk}'), det, [fk], unique=False)
        op.create_foreign_key(f'fk_{det}_{fk}', det, enc, [fk], ['id'])
    agrupar(op.get_bind())


def downgrade():
    for enc, det, fk, _, _ in GRUPOS:
        # Sin drop_index: MariaDB no suelta un índice que respalda una FK
        # (errno 1553); se va con la columna.
        op.drop_constraint(f'fk_{det}_{fk}', det, type_='foreignkey')
        op.drop_column(det, fk)
        op.drop_table(enc)
