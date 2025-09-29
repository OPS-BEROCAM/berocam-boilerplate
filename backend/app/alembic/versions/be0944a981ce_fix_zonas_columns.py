"""fix zonas columns

Revision ID: be0944a981ce
Revises: 61eb10c36000
Create Date: 2025-09-08 12:19:56.530877

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'be0944a981ce'
down_revision = '61eb10c36000'
branch_labels = None
depends_on = None


def upgrade():
    # columnas de horario (todas nullable)
    op.add_column("zona_geografica", sa.Column("sabado_inicio", sa.Time(), nullable=True))
    op.add_column("zona_geografica", sa.Column("sabado_fin",    sa.Time(), nullable=True))
    op.add_column("zona_geografica", sa.Column("domingo_inicio", sa.Time(), nullable=True))
    op.add_column("zona_geografica", sa.Column("domingo_fin",    sa.Time(), nullable=True))
    op.add_column("zona_geografica", sa.Column("festivo_inicio", sa.Time(), nullable=True))
    op.add_column("zona_geografica", sa.Column("festivo_fin",    sa.Time(), nullable=True))

    # flags habil (nullable -> backfill -> not null)
    op.add_column("zona_geografica", sa.Column("sabado_habil",  sa.Boolean(), nullable=True))
    op.execute("UPDATE zona_geografica SET sabado_habil  = 0 WHERE sabado_habil  IS NULL;")
    op.alter_column("zona_geografica", "sabado_habil",  existing_type=sa.Boolean(), nullable=False)

    op.add_column("zona_geografica", sa.Column("domingo_habil", sa.Boolean(), nullable=True))
    op.execute("UPDATE zona_geografica SET domingo_habil = 0 WHERE domingo_habil IS NULL;")
    op.alter_column("zona_geografica", "domingo_habil", existing_type=sa.Boolean(), nullable=False)

    op.add_column("zona_geografica", sa.Column("festivo_habil", sa.Boolean(), nullable=True))
    op.execute("UPDATE zona_geografica SET festivo_habil = 0 WHERE festivo_habil IS NULL;")
    op.alter_column("zona_geografica", "festivo_habil", existing_type=sa.Boolean(), nullable=False)

def downgrade():
    for col in ("festivo_habil","festivo_fin","festivo_inicio",
                "domingo_habil","domingo_fin","domingo_inicio",
                "sabado_habil","sabado_fin","sabado_inicio"):
        try:
            op.drop_column("zona_geografica", col)
        except Exception:
            pass