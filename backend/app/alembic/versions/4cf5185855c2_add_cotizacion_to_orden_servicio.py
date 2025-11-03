"""add cotizacion to orden_servicio

Revision ID: 4cf5185855c2
Revises: ab270ab1ce40
Create Date: 2025-11-03 14:16:49.574343

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mssql


# revision identifiers, used by Alembic.
revision = '4cf5185855c2'
down_revision = 'ab270ab1ce40'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "orden_servicio",
        sa.Column("cotizacion", mssql.NVARCHAR(length=None), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("orden_servicio", "cotizacion")
