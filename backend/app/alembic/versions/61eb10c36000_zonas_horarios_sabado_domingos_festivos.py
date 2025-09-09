"""zonas: horarios sabado/domingos/festivos

Revision ID: 61eb10c36000
Revises: 2b2bc42c2bd5
Create Date: 2025-09-08 11:34:05.094072

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mssql

# revision identifiers, used by Alembic.
revision = '61eb10c36000'
down_revision = '2b2bc42c2bd5'
branch_labels = None
depends_on = None


def upgrade():
    # --- columnas de horario (todas nullable) ---
    op.add_column("zona_geografica", sa.Column("sabado_inicio", sa.Time(), nullable=True))
    op.add_column("zona_geografica", sa.Column("sabado_fin",    sa.Time(), nullable=True))

    op.add_column("zona_geografica", sa.Column("domingo_inicio", sa.Time(), nullable=True))
    op.add_column("zona_geografica", sa.Column("domingo_fin",    sa.Time(), nullable=True))

    op.add_column("zona_geografica", sa.Column("festivo_inicio", sa.Time(), nullable=True))
    op.add_column("zona_geografica", sa.Column("festivo_fin",    sa.Time(), nullable=True))

    # --- sabado_habil: nullable -> backfill -> not null ---
    op.add_column("zona_geografica", sa.Column("sabado_habil", sa.Boolean(), nullable=True))
    op.execute("UPDATE zona_geografica SET sabado_habil = 0 WHERE sabado_habil IS NULL;")
    op.alter_column("zona_geografica", "sabado_habil", existing_type=sa.Boolean(), nullable=False)

    # --- domingo_habil ---
    op.add_column("zona_geografica", sa.Column("domingo_habil", sa.Boolean(), nullable=True))
    op.execute("UPDATE zona_geografica SET domingo_habil = 0 WHERE domingo_habil IS NULL;")
    op.alter_column("zona_geografica", "domingo_habil", existing_type=sa.Boolean(), nullable=False)

    # --- festivo_habil ---
    op.add_column("zona_geografica", sa.Column("festivo_habil", sa.Boolean(), nullable=True))
    op.execute("UPDATE zona_geografica SET festivo_habil = 0 WHERE festivo_habil IS NULL;")
    op.alter_column("zona_geografica", "festivo_habil", existing_type=sa.Boolean(), nullable=False)

    # (Opcional) CHECKS de integridad (MSSQL usa 0/1 en vez de false/true)
    try:
        op.create_check_constraint("chk_lv_inicio_fin", "zona_geografica", "jornada_inicio < jornada_fin")
        op.create_check_constraint(
            "chk_sabado_rango", "zona_geografica",
            "(sabado_habil = 0) OR (sabado_inicio IS NOT NULL AND sabado_fin IS NOT NULL AND sabado_inicio < sabado_fin)"
        )
        op.create_check_constraint(
            "chk_domingo_rango", "zona_geografica",
            "(domingo_habil = 0) OR (domingo_inicio IS NOT NULL AND domingo_fin IS NOT NULL AND domingo_inicio < domingo_fin)"
        )
        op.create_check_constraint(
            "chk_festivo_rango", "zona_geografica",
            "(festivo_habil = 0) OR (festivo_inicio IS NOT NULL AND festivo_fin IS NOT NULL AND festivo_inicio < festivo_fin)"
        )
    except Exception:
        pass

def downgrade():
    # Quitar CHECK CONSTRAINTS si existen (MSSQL)
    for name in ("chk_festivo_rango","chk_domingo_rango","chk_sabado_rango","chk_lv_inicio_fin"):
        try:
            op.drop_constraint(name, "zona_geografica", type_="check")
        except Exception:
            pass

    # Quitar columnas en orden inverso (cualquiera sirve; uso uno seguro)
    for col in (
        "festivo_habil","festivo_fin","festivo_inicio",
        "domingo_habil","domingo_fin","domingo_inicio",
        "sabado_habil","sabado_fin","sabado_inicio"
    ):
        try:
            op.drop_column("zona_geografica", col)
        except Exception:
            pass
