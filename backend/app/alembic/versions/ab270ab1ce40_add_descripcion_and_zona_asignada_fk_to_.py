"""add descripcion and zona_asignada FK to direccion_cliente

Revision ID: ab270ab1ce40
Revises: 511eaadb295a
Create Date: 2025-11-03 12:37:24.328126

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mssql


# revision identifiers, used by Alembic.
revision = 'ab270ab1ce40'
down_revision = '511eaadb295a'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "direccion_cliente",
        sa.Column("descripcion", mssql.NVARCHAR(length=None), nullable=True),
    )
    op.add_column(
        "direccion_cliente",
        sa.Column("zona_asignada", mssql.UNIQUEIDENTIFIER(), nullable=True),
    )
    op.create_foreign_key(
        "fk_direccion_cliente_zona_asignada",
        "direccion_cliente",
        "zona_geografica",
        ["zona_asignada"],
        ["id"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_direccion_cliente_zona_asignada",
        "direccion_cliente",
        type_="foreignkey",
    )
    op.drop_column("direccion_cliente", "zona_asignada")
    op.drop_column("direccion_cliente", "descripcion")