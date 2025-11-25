"""add index servicio_asignado disponibilidad

Revision ID: c4bb2b9972c4
Revises: e30126639280
Create Date: 2025-11-25 11:17:02.104851

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'c4bb2b9972c4'
down_revision = 'e30126639280'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "ix_servicio_asignado_empresa_zona_fecha_hora_ini",
        "servicio_asignado",
        ["empresa_id", "zona_id", "fecha", "hora_inicio"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_servicio_asignado_empresa_zona_fecha_hora_ini",
        table_name="servicio_asignado",
    )