"""_orden_many_asignaciones

Revision ID: b4562c9b7716
Revises: 6bd3678d784c
Create Date: 2025-09-15 11:10:04.039521

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'b4562c9b7716'
down_revision = '6bd3678d784c'
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    insp = sa.inspect(bind)
    schema = bind.dialect.default_schema_name  # en MSSQL suele ser 'dbo'

    # 1) Intentar borrar UNIQUE CONSTRAINT sobre orden_id (si existe)
    try:
        uniques = insp.get_unique_constraints(TABLE, schema=schema)
        for uc in uniques:
            cols = [c.lower() for c in (uc.get("column_names") or [])]
            if cols == [COL]:
                op.drop_constraint(uc["name"], TABLE, type_="unique")
                break
    except Exception:
        # seguimos; algunos dialectos no soportan esta introspección
        pass

    # 2) Intentar borrar ÍNDICE ÚNICO sobre orden_id (si existe)
    try:
        indexes = insp.get_indexes(TABLE, schema=schema)
        for ix in indexes:
            cols = [c.lower() for c in (ix.get("column_names") or [])]
            if bool(ix.get("unique")) and cols == [COL]:
                op.drop_index(ix["name"], table_name=TABLE, schema=schema)
                break
    except Exception:
        pass

    # 3) (Opcional pero recomendable) crear índice normal para buscar por orden_id
    try:
        op.create_index(
            "ix_servicio_asignado_orden_id",
            TABLE,
            [COL],
            unique=False,
            schema=schema,
        )
    except Exception:
        # si ya existía, ignorar
        pass


def downgrade():
    bind = op.get_bind()
    schema = bind.dialect.default_schema_name

    # Quitar el índice normal
    try:
        op.drop_index("ix_servicio_asignado_orden_id", table_name=TABLE, schema=schema)
    except Exception:
        pass

    # Volver a imponer unicidad (⚠️ fallará si ya tienes varias filas con la misma orden)
    op.create_unique_constraint(
        "uq_servicio_asignado_orden_id",
        TABLE,
        [COL],
        schema=schema,
    )