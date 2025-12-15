"""add tipo_facturacion to servicio

Revision ID: 8b6f2b4c76a7
Revises: 7d0b30c5a7cd
Create Date: 2025-12-13 12:40:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '8b6f2b4c76a7'
down_revision = '7d0b30c5a7cd'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "servicio",
        sa.Column("tipo_facturacion", sa.String(length=50), nullable=True, server_default="puntual"),
    )
    op.alter_column("servicio", "tipo_facturacion", server_default=None)


def downgrade():
    op.drop_column("servicio", "tipo_facturacion")
