"""add_acces_template_cols.py

Revision ID: d4b799ed05bf
Revises: 64b0e16fc494
Create Date: 2025-11-13 13:53:48.906123

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'd4b799ed05bf'
down_revision = '64b0e16fc494'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("empresa", sa.Column("whatsapp_template_access_name", sa.String(length=255), nullable=True))
    op.add_column("empresa", sa.Column("whatsapp_template_access_lang", sa.String(length=32), nullable=True))

def downgrade():
    op.drop_column("empresa", "whatsapp_template_access_lang")
    op.drop_column("empresa", "whatsapp_template_access_name")