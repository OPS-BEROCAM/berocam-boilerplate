"""add default_language to empresa

Revision ID: e30126639280
Revises: 3732a4b29240
Create Date: 2025-11-20 11:29:27.121046

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'e30126639280'
down_revision = '3732a4b29240'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "empresa",
        sa.Column(
            "default_language",
            sa.String(length=5),
            nullable=False,
            server_default="es",
        ),
    )

    # Opcional: una vez rellenados los registros existentes,
    # quitamos el server_default para que la lógica viva en la app.
    op.alter_column("empresa", "default_language", server_default=None)


def downgrade() -> None:
    op.drop_column("empresa", "default_language")
