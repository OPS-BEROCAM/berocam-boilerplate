"""add ast_pricing_rules to servicio

Revision ID: 7d0b30c5a7cd
Revises: 3ed0f0d960cb
Create Date: 2025-01-09 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '7d0b30c5a7cd'
down_revision = '3ed0f0d960cb'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "servicio",
        sa.Column("ast_pricing_rules", sa.JSON(), nullable=True),
    )


def downgrade():
    op.drop_column("servicio", "ast_pricing_rules")
