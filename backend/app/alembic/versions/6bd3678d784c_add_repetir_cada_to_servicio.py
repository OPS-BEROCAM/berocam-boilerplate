"""add_repetir_cada_to_servicio

Revision ID: 6bd3678d784c
Revises: 8d9c48311b15
Create Date: 2025-09-12 12:33:13.618432

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '6bd3678d784c'
down_revision = '8d9c48311b15'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("servicio", sa.Column("repetir_cada", sa.Integer(), nullable=True))
    op.create_check_constraint(
        "ck_servicio_repetir_cada_pos",
        "servicio",
        "repetir_cada IS NULL OR repetir_cada > 0"
    )

def downgrade():
    op.drop_constraint("ck_servicio_repetir_cada_pos", "servicio", type_="check")
    op.drop_column("servicio", "repetir_cada")
