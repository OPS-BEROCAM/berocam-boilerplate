"""add pricing columns to servicio and opciones_servicio

Revision ID: 3ed0f0d960cb
Revises: c4bb2b9972c4
Create Date: 2025-12-09 17:15:59.241732

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '3ed0f0d960cb'
down_revision = 'c4bb2b9972c4'
branch_labels = None
depends_on = None


def upgrade():
    # Tabla servicio
    op.add_column(
        "servicio",
        sa.Column("pricing_params", sa.JSON(), nullable=True),
    )
    op.add_column(
        "servicio",
        sa.Column("pricing_params_version", sa.Integer(), nullable=False, server_default="0"),
    )
    # quitar server_default después si quieres:
    op.alter_column(
        "servicio",
        "pricing_params_version",
        server_default=None,
    )

    # Tabla opciones_servicio
    op.add_column(
        "opciones_servicio",
        sa.Column("pricing_formula_ast", sa.JSON(), nullable=True),
    )
    op.add_column(
        "opciones_servicio",
        sa.Column("pricing_formula_version", sa.Integer(), nullable=False, server_default="0"),
    )
    op.alter_column(
        "opciones_servicio",
        "pricing_formula_version",
        server_default=None,
    )

def downgrade():
    op.drop_column("opciones_servicio", "pricing_formula_version")
    op.drop_column("opciones_servicio", "pricing_formula_ast")
    op.drop_column("servicio", "pricing_params_version")
    op.drop_column("servicio", "pricing_params")
