"""remove pricing_formula columns from opciones_servicio

Revision ID: a1c2d3e4f5
Revises: 9c3f8b2e3a12
Create Date: 2025-12-13 21:15:00.000000

"""
from alembic import op


revision = 'a1c2d3e4f5'
down_revision = '9c3f8b2e3a12'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("opciones_servicio") as batch_op:
        batch_op.drop_column("pricing_formula_ast")
        batch_op.drop_column("pricing_formula_version")


def downgrade():
    import sqlalchemy as sa
    with op.batch_alter_table("opciones_servicio") as batch_op:
        batch_op.add_column(sa.Column("pricing_formula_version", sa.Integer(), nullable=False, server_default="0"))
        batch_op.add_column(sa.Column("pricing_formula_ast", sa.JSON(), nullable=True))
        batch_op.alter_column("pricing_formula_version", server_default=None)
