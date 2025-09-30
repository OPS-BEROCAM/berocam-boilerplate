"""zona_geografica.descripcion text

Revision ID: 045205349f6d
Revises: f67f2585eeb3
Create Date: 2025-09-30 12:05:03.319998

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mssql

# revision identifiers, used by Alembic.
revision = '045205349f6d'
down_revision = 'f67f2585eeb3'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        'zona_geografica',
        sa.Column('descripcion', sa.dialects.mssql.VARCHAR(None), nullable=True)
    )

def downgrade():
    op.drop_column('zona_geografica', 'descripcion')