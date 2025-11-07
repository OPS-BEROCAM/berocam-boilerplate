"""add_responsable_recurso_to_orden_servicio

Revision ID: db908978e1c1
Revises: fa1a79108dc5
Create Date: 2025-11-07 14:49:58.176704

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mssql


# revision identifiers, used by Alembic.
revision = 'db908978e1c1'
down_revision = 'fa1a79108dc5'
branch_labels = None
depends_on = None

def upgrade() -> None:
    op.add_column(
        "orden_servicio",
        sa.Column(
            "responsable_recurso_id",
            mssql.UNIQUEIDENTIFIER,  
            nullable=True,
        ),
    )
    op.create_foreign_key(
        "fk_orden_servicio_responsable_recurso",
        "orden_servicio",
        "recurso",
        ["responsable_recurso_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_orden_servicio_responsable_recurso",
        "orden_servicio",
        type_="foreignkey",
    )
    op.drop_column("orden_servicio", "responsable_recurso_id")
