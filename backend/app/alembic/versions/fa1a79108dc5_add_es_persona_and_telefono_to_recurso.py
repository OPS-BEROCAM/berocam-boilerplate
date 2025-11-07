"""add_es_persona_and_telefono_to_recurso

Revision ID: fa1a79108dc5
Revises: ca10b07e8a65
Create Date: 2025-11-07 14:21:39.918143

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'fa1a79108dc5'
down_revision = 'ca10b07e8a65'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # SQL Server: Boolean -> BIT, usamos server_default 0 para rellenar filas existentes
    op.add_column(
        "recurso",
        sa.Column(
            "es_persona",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("0"),  # para SQL Server
        ),
    )

    op.add_column(
        "recurso",
        sa.Column(
            "telefono",
            sa.String(length=30),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("recurso", "telefono")
    op.drop_column("recurso", "es_persona")
