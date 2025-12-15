"""add post pricing fields to servicio

Revision ID: 9c3f8b2e3a12
Revises: 8b6f2b4c76a7
Create Date: 2025-12-13 21:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '9c3f8b2e3a12'
down_revision = '8b6f2b4c76a7'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "servicio",
        sa.Column("post_pricing_formula", sa.JSON(), nullable=True),
    )
    op.add_column(
        "servicio",
        sa.Column("pricing_inconsistencias", sa.JSON(), nullable=True),
    )


def downgrade():
    op.drop_column("servicio", "pricing_inconsistencias")
    op.drop_column("servicio", "post_pricing_formula")
