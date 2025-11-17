"""add_cuotas_comunidad

Revision ID: e2ba8af9566d
Revises: d4b799ed05bf
Create Date: 2025-11-17 16:16:36.172076

"""
from alembic import op
import sqlalchemy as sa
from typing import Sequence, Union
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision = 'e2ba8af9566d'
down_revision = 'd4b799ed05bf'
branch_labels = None
depends_on = None

def upgrade() -> None:
    # Tipos ENUM — para MSSQL no llamamos .create() ni nada raro,
    # simplemente los usamos como columnas VARCHAR + CHECK interno.
    estado_cuota_enum = sa.Enum(
        "pendiente",
        "pagada",
        "impagada",
        "anulada",
        name="estado_cuota_enum",
    )
    tipo_pago_cuota_enum = sa.Enum(
        "sin_definir",
        "domiciliacion",
        "transferencia",
        "efectivo",
        "tarjeta",
        "otro",
        name="tipo_pago_cuota_enum",
    )

    # ==== TABLA cuotas_comunidad ====
    op.create_table(
        "cuotas_comunidad",
        sa.Column("id", sa.dialects.mssql.UNIQUEIDENTIFIER, primary_key=True, nullable=False),
        sa.Column(
            "empresa_id",
            sa.dialects.mssql.UNIQUEIDENTIFIER,
            sa.ForeignKey("empresa.id"),
            nullable=False,
        ),
        sa.Column(
            "direccion_id",
            sa.dialects.mssql.UNIQUEIDENTIFIER,
            sa.ForeignKey("direccion_cliente.id"),
            nullable=False,
        ),
        sa.Column(
            "cliente_id",
            sa.dialects.mssql.UNIQUEIDENTIFIER,
            sa.ForeignKey("cliente.id"),
            nullable=False,
        ),
        sa.Column("anio", sa.Integer(), nullable=False),
        sa.Column("mes", sa.Integer(), nullable=False),
        sa.Column("fecha_vencimiento", sa.Date(), nullable=True),
        sa.Column(
            "estado_pago",
            estado_cuota_enum,
            nullable=False,
            server_default="pendiente",
        ),
        sa.Column("fecha_pago", sa.Date(), nullable=True),
        sa.Column(
            "tipo_pago",
            tipo_pago_cuota_enum,
            nullable=False,
            server_default="sin_definir",
        ),
        sa.Column(
            "importe_total",
            sa.Numeric(10, 2),
            nullable=False,
            server_default="0",
        ),
        sa.Column("notas", sa.Text(), nullable=True),
        # OJO: quitamos el DEFAULT now() porque en MSSQL no existe.
        # Dejamos que lo ponga la app vía SQLAlchemy (default=datetime.utcnow en el modelo).
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "empresa_id",
            "direccion_id",
            "anio",
            "mes",
            name="uq_cuota_direccion_mes",
        ),
    )

    # Índices para cuotas_comunidad
    op.create_index(
        "ix_cuotas_comunidad_empresa_id",
        "cuotas_comunidad",
        ["empresa_id"],
    )
    op.create_index(
        "ix_cuotas_comunidad_direccion_id",
        "cuotas_comunidad",
        ["direccion_id"],
    )
    op.create_index(
        "ix_cuotas_comunidad_cliente_id",
        "cuotas_comunidad",
        ["cliente_id"],
    )
    op.create_index(
        "ix_cuotas_comunidad_estado_pago",
        "cuotas_comunidad",
        ["estado_pago"],
    )

    # ==== TABLA cuotas_comunidad_lineas ====
    op.create_table(
        "cuotas_comunidad_lineas",
        sa.Column("id", sa.dialects.mssql.UNIQUEIDENTIFIER, primary_key=True, nullable=False),
        sa.Column(
            "cuota_id",
            sa.dialects.mssql.UNIQUEIDENTIFIER,
            sa.ForeignKey("cuotas_comunidad.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("concepto", sa.String(length=255), nullable=False),
        sa.Column("descripcion", sa.Text(), nullable=True),
        sa.Column(
            "importe",
            sa.Numeric(10, 2),
            nullable=False,
            server_default="0",
        ),
        sa.Column("orden", sa.Integer(), nullable=False, server_default="0"),
    )

    op.create_index(
        "ix_cuotas_comunidad_lineas_cuota_id",
        "cuotas_comunidad_lineas",
        ["cuota_id"],
    )


def downgrade() -> None:
    # Borramos primero la tabla hija
    op.drop_index(
        "ix_cuotas_comunidad_lineas_cuota_id",
        table_name="cuotas_comunidad_lineas",
    )
    op.drop_table("cuotas_comunidad_lineas")

    # Luego índices y tabla principal
    op.drop_index(
        "ix_cuotas_comunidad_estado_pago",
        table_name="cuotas_comunidad",
    )
    op.drop_index(
        "ix_cuotas_comunidad_cliente_id",
        table_name="cuotas_comunidad",
    )
    op.drop_index(
        "ix_cuotas_comunidad_direccion_id",
        table_name="cuotas_comunidad",
    )
    op.drop_index(
        "ix_cuotas_comunidad_empresa_id",
        table_name="cuotas_comunidad",
    )
    op.drop_table("cuotas_comunidad")