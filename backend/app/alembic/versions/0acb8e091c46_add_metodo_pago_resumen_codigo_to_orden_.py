"""add metodo_pago_resumen_codigo_to_orden_servicio

Revision ID: 0acb8e091c46
Revises: 41705fe6b5f0
Create Date: 2025-11-03 11:54:44.290043

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mssql


# revision identifiers, used by Alembic.
revision = '0acb8e091c46'
down_revision = '41705fe6b5f0'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "orden_servicio",
        sa.Column("metodo_pago", mssql.NVARCHAR(length=None), nullable=True),
    )
    op.add_column(
        "orden_servicio",
        sa.Column("resumen", mssql.NVARCHAR(length=None), nullable=True),
    )
    op.add_column(
        "orden_servicio",
        sa.Column("codigo", mssql.NVARCHAR(length=None), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("orden_servicio", "codigo")
    op.drop_column("orden_servicio", "resumen")
    op.drop_column("orden_servicio", "metodo_pago")