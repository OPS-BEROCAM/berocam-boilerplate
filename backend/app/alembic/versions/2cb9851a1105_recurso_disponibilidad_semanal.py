"""recurso_disponibilidad semanal

Revision ID: 2cb9851a1105
Revises: 045205349f6d
Create Date: 2025-09-30 13:01:37.003635

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mssql

# revision identifiers, used by Alembic.
revision = '2cb9851a1105'
down_revision = '045205349f6d'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "recurso_disponibilidad",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("empresa_id", sa.Uuid(), sa.ForeignKey("empresa.id"), nullable=False),
        sa.Column("recurso_id", sa.Uuid(), sa.ForeignKey("recurso.id", ondelete="CASCADE"), nullable=False),
        sa.Column("dia_semana", sa.Integer(), nullable=False),
        sa.Column("habil", sa.Boolean(), nullable=False),
        sa.Column("hora_inicio", sa.Time(), nullable=True),
        sa.Column("hora_fin", sa.Time(), nullable=True),
        sa.UniqueConstraint("recurso_id", "dia_semana", name="uq_recurso_dia"),
    )
    op.create_index(
        "ix_recurso_disponibilidad_empresa_recurso",
        "recurso_disponibilidad",
        ["empresa_id", "recurso_id"],
        unique=False,
    )

def downgrade():
    op.drop_index("ix_recurso_disponibilidad_empresa_recurso", table_name="recurso_disponibilidad")
    op.drop_table("recurso_disponibilidad")
