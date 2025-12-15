"""readd pricing_formula columns to opciones_servicio

Revision ID: b2f0c1d4e6ab
Revises: a1c2d3e4f5
Create Date: 2025-12-15 12:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "b2f0c1d4e6ab"
down_revision = "a1c2d3e4f5"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("opciones_servicio") as batch_op:
        batch_op.add_column(sa.Column("pricing_formula_ast", sa.JSON(), nullable=True))
        batch_op.add_column(
            sa.Column("pricing_formula_version", sa.Integer(), nullable=False, server_default="0")
        )
        batch_op.alter_column("pricing_formula_version", server_default=None)


def downgrade():
    with op.batch_alter_table("opciones_servicio") as batch_op:
        batch_op.drop_column("pricing_formula_version")
        batch_op.drop_column("pricing_formula_ast")
