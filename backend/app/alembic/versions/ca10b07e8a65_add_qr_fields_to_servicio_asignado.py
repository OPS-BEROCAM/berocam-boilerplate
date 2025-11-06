"""add_qr_fields_to_servicio_asignado

Revision ID: ca10b07e8a65
Revises: ebed5151ac44
Create Date: 2025-11-05 13:01:36.912777

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'ca10b07e8a65'
down_revision = 'ebed5151ac44'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "servicio_asignado",
        sa.Column(
            "qr_verified_at",
            sa.DateTime(),
            nullable=True,
            comment="Momento en que se verificó correctamente el QR para esta asignación",
        ),
    )
    op.add_column(
        "servicio_asignado",
        sa.Column(
            "qr_last_value",
            sa.Text(),
            nullable=True,
            comment="Último valor de QR leído durante la verificación",
        ),
    )


def downgrade() -> None:
    op.drop_column("servicio_asignado", "qr_last_value")
    op.drop_column("servicio_asignado", "qr_verified_at")