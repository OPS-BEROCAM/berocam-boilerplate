"""tabla festivos zona

Revision ID: 1ae44eac6235
Revises: be0944a981ce
Create Date: 2025-09-09 12:12:16.144605

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mssql

# revision identifiers, used by Alembic.
revision = '1ae44eac6235'
down_revision = 'be0944a981ce'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "festivo_zona",
        sa.Column(
            "id",
            mssql.UNIQUEIDENTIFIER,
            primary_key=True,
            nullable=False,
            server_default=sa.text("NEWID()"),
        ),
        sa.Column(
            "empresa_id",
            mssql.UNIQUEIDENTIFIER,
            sa.ForeignKey("empresa.id"),
            nullable=False,
        ),
        sa.Column(
            "zona_id",
            mssql.UNIQUEIDENTIFIER,
            sa.ForeignKey("zona_geografica.id"),
            nullable=True,  # NULL => aplica a todas las zonas de la empresa
        ),
        sa.Column("fecha", sa.Date(), nullable=True),  # fecha concreta (con año)
        sa.Column(
            "recurrente", sa.Boolean(), nullable=False, server_default=sa.text("0")
        ),  # mismo día/mes cada año
        sa.Column("dia", sa.SmallInteger(), nullable=True),
        sa.Column("mes", sa.SmallInteger(), nullable=True),
        sa.Column("descripcion", sa.Text(), nullable=True),
        sa.Column(
            "activo", sa.Boolean(), nullable=False, server_default=sa.text("1")
        ),
    )

    op.create_index(
        "ix_fz_emp_zona_fecha",
        "festivo_zona",
        ["empresa_id", "zona_id", "fecha"],
        unique=False,
    )
    op.create_index(
        "ix_fz_emp_zona_rec",
        "festivo_zona",
        ["empresa_id", "zona_id", "recurrente", "mes", "dia"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_fz_emp_zona_rec", table_name="festivo_zona")
    op.drop_index("ix_fz_emp_zona_fecha", table_name="festivo_zona")
    op.drop_table("festivo_zona")