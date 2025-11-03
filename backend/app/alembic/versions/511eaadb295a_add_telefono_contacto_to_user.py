"""add telefono_contacto to user

Revision ID: 511eaadb295a
Revises: 0acb8e091c46
Create Date: 2025-11-03 12:12:16.690807

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mssql


# revision identifiers, used by Alembic.
revision = '511eaadb295a'
down_revision = '0acb8e091c46'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "user",
        sa.Column("telefono_contacto", mssql.NVARCHAR(length=50), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("user", "telefono_contacto")
