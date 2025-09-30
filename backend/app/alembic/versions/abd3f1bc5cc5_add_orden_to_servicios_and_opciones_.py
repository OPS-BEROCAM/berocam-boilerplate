"""add orden to servicios and opciones_servicio

Revision ID: abd3f1bc5cc5
Revises: 2cb9851a1105
Create Date: 2025-09-30 17:17:34.169434

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'abd3f1bc5cc5'
down_revision = '2cb9851a1105'
branch_labels = None
depends_on = None


def upgrade():
    # Servicios
    op.add_column('servicio', sa.Column('orden', sa.Integer(), nullable=False, server_default='0'))
    # Opciones de servicio
    op.add_column('opciones_servicio', sa.Column('orden', sa.Integer(), nullable=False, server_default='0'))

    # (Opcional) índices si vas a ordenar mucho por orden
    op.create_index('ix_servicios_orden', 'servicio', ['orden'])
    op.create_index('ix_opciones_servicio_orden', 'opciones_servicio', ['orden'])

    # quitar server_default si quieres que quede solo default en ORM
    op.alter_column('servicio', 'orden', server_default=None)
    op.alter_column('opciones_servicio', 'orden', server_default=None)

def downgrade():
    op.drop_index('ix_opciones_servicio_orden', table_name='opciones_servicio')
    op.drop_index('ix_servicios_orden', table_name='servicio')
    op.drop_column('opciones_servicio', 'orden')
    op.drop_column('servicio', 'orden')