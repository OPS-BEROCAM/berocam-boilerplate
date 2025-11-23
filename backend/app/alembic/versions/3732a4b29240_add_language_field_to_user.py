"""add_language field to user

Revision ID: 3732a4b29240
Revises: e2ba8af9566d
Create Date: 2025-11-18 13:53:38.402507

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '3732a4b29240'
down_revision = 'e2ba8af9566d'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "user",  
        sa.Column(
            "language",
            sa.String(length=5),
            nullable=False,
            server_default="es",  # default inicial en BBDD
        ),
    )


def downgrade() -> None:
    op.drop_column("user", "language")