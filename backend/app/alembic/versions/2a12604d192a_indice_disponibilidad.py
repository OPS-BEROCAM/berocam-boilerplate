"""indice disponibilidad

Revision ID: 2a12604d192a
Revises: 07dcb3b4128f
Create Date: 2025-10-01 12:12:02.808296

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '2a12604d192a'
down_revision = '07dcb3b4128f'
branch_labels = None
depends_on = None


def upgrade():
    op.create_index(
    "ix_recurso_disponibilidad_dia_habil",
    "recurso_disponibilidad",
    ["dia_semana", "habil"],
    unique=False,
)


def downgrade():
    pass
