"""add tablas edificio y acceso

Revision ID: 64b0e16fc494
Revises: db908978e1c1
Create Date: 2025-11-11 11:46:29.968391

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '64b0e16fc494'
down_revision = 'db908978e1c1'
branch_labels = None
depends_on = None

def upgrade() -> None:
    # -----------------------------
    # Tabla de edificios/instalaciones
    # -----------------------------
    op.create_table(
        "edificio",
        sa.Column("id", sa.Uuid(), nullable=False, primary_key=True),
        sa.Column(
            "empresa_id",
            sa.Uuid(),
            sa.ForeignKey("empresa.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("nombre", sa.String(length=120), nullable=False),
        sa.Column("descripcion", sa.String(length=512), nullable=True),
    )
    op.create_index("ix_edificio_empresa_id", "edificio", ["empresa_id"])

    # -----------------------------
    # Tabla de accesos
    # -----------------------------
    op.create_table(
        "acceso",
        sa.Column("id", sa.Uuid(), nullable=False, primary_key=True),

        sa.Column(
            "empresa_id",
            sa.Uuid(),
            sa.ForeignKey("empresa.id", ondelete="CASCADE"),
            nullable=False,
        ),
        # Sin CASCADE para evitar multiple cascade paths en SQL Server
        sa.Column(
            "edificio_id",
            sa.Uuid(),
            sa.ForeignKey("edificio.id"),
            nullable=False,
        ),
        sa.Column(
            "direccion_id",
            sa.Uuid(),
            sa.ForeignKey("direccion_cliente.id"),
            nullable=True,
        ),

        sa.Column("nombre_completo", sa.String(length=255), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("telefono", sa.String(length=20), nullable=True),
        sa.Column("numero_documento", sa.String(length=50), nullable=True),

        sa.Column(
            "enviar_autorizado",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column("matricula_vehiculo", sa.String(length=32), nullable=True),
        sa.Column(
            "num_acompanantes",
            sa.SmallInteger(),
            nullable=False,
            server_default=sa.text("0"),
        ),

        sa.Column("fecha_hora_entrada", sa.DateTime(), nullable=False),
        sa.Column("fecha_hora_salida", sa.DateTime(), nullable=False),
        sa.Column(
            "margen_entrada",
            sa.SmallInteger(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "margen_salida",
            sa.SmallInteger(),
            nullable=False,
            server_default=sa.text("0"),
        ),

        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("SYSUTCDATETIME()"),
        ),
        sa.Column("modified_at", sa.DateTime(), nullable=True),

        sa.Column(
            "estado",
            sa.String(length=20),
            nullable=False,
            server_default=sa.text("'pendiente'"),
        ),

        sa.Column(
            "created_by",
            sa.Uuid(),
            sa.ForeignKey("user.id"),
            nullable=True,
        ),
        sa.Column(
            "managed_by",
            sa.Uuid(),
            sa.ForeignKey("user.id"),
            nullable=True,
        ),

        sa.Column("qr_value", sa.Text(), nullable=True),
        sa.Column("qr_url_operador", sa.Text(), nullable=True),
    )

    op.create_index("ix_acceso_empresa_id", "acceso", ["empresa_id"])
    op.create_index("ix_acceso_edificio_id", "acceso", ["edificio_id"])
    op.create_index("ix_acceso_estado", "acceso", ["estado"])
    op.create_index(
        "ix_acceso_fecha_hora_entrada",
        "acceso",
        ["fecha_hora_entrada"],
    )


def downgrade() -> None:
    op.drop_index("ix_acceso_fecha_hora_entrada", table_name="acceso")
    op.drop_index("ix_acceso_estado", table_name="acceso")
    op.drop_index("ix_acceso_edificio_id", table_name="acceso")
    op.drop_index("ix_acceso_empresa_id", table_name="acceso")
    op.drop_table("acceso")

    op.drop_index("ix_edificio_empresa_id", table_name="edificio")
    op.drop_table("edificio")