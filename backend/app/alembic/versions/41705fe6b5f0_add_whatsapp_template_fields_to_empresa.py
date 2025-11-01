"""add whatsapp template fields to empresa

Revision ID: 41705fe6b5f0
Revises: 2a12604d192a
Create Date: 2025-10-31 10:24:13.223868

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mssql

# revision identifiers, used by Alembic.
revision = '41705fe6b5f0'
down_revision = '2a12604d192a'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Añadimos columnas NULLABLE para no afectar registros existentes
    op.add_column(
        "empresa",
        sa.Column("whatsapp_template_confirm_name", sa.String(length=200), nullable=True),
    )
    op.add_column(
        "empresa",
        sa.Column("whatsapp_template_confirm_lang", sa.String(length=10), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("empresa", "whatsapp_template_confirm_lang")
    op.drop_column("empresa", "whatsapp_template_confirm_name")