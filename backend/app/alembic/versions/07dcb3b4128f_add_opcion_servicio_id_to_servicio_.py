"""add opcion_servicio_id to servicio_asignado

Revision ID: 07dcb3b4128f
Revises: abd3f1bc5cc5
Create Date: 2025-10-01 11:58:02.005322

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mssql


# revision identifiers, used by Alembic.
revision = '07dcb3b4128f'
down_revision = 'abd3f1bc5cc5'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Añadir columna (nullable) tipo UUID
    op.add_column(
        'servicio_asignado',
        sa.Column('opcion_servicio_id', mssql.UNIQUEIDENTIFIER, nullable=True)
    )

    # Índice para acelerar búsquedas por opción
    op.create_index(
        'ix_servicio_asignado_opcion_servicio_id',
        'servicio_asignado',
        ['opcion_servicio_id'],
        unique=False
    )

    # FK a opciones_servicio.id con ondelete SET NULL
    op.create_foreign_key(
        'fk_servicio_asignado_opcion_servicio',
        'servicio_asignado',
        'opciones_servicio',
        ['opcion_servicio_id'],
        ['id'],
        ondelete='SET NULL'
    )


def downgrade() -> None:
    op.drop_constraint('fk_servicio_asignado_opcion_servicio', 'servicio_asignado', type_='foreignkey')
    op.drop_index('ix_servicio_asignado_opcion_servicio_id', table_name='servicio_asignado')
    op.drop_column('servicio_asignado', 'opcion_servicio_id')