"""remove ast_pricing_rules column, add post_pricing_params to servicio

Revision ID: c7f9c5cf0e1a
Revises: b2f0c1d4e6ab
Create Date: 2025-01-15 12:00:00.000000
"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "c7f9c5cf0e1a"
down_revision = "b2f0c1d4e6ab"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("servicio") as batch_op:
        batch_op.drop_column("ast_pricing_rules")
        batch_op.add_column(sa.Column("post_pricing_params", sa.JSON(), nullable=True))


def downgrade():
    with op.batch_alter_table("servicio") as batch_op:
        batch_op.drop_column("post_pricing_params")
        batch_op.add_column(sa.Column("ast_pricing_rules", sa.JSON(), nullable=True))
