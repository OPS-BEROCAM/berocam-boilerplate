"""
servicio opciones + requisitos por opcion

Revision ID: 8d9c48311b15
Revises: 1ae44eac6235
Create Date: 2025-09-10 09:12:34.708385
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import text
from sqlalchemy.dialects import mssql


# revision identifiers, used by Alembic.
revision = '8d9c48311b15'
down_revision = '1ae44eac6235'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1) Tabla opciones_servicio
    op.create_table(
        "opciones_servicio",
        sa.Column(
            "id",
            mssql.UNIQUEIDENTIFIER,
            primary_key=True,
            nullable=False,
            server_default=sa.text("NEWID()"),
        ),
        sa.Column(
            "servicio_id",
            mssql.UNIQUEIDENTIFIER,
            sa.ForeignKey("servicio.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("descripcion", sa.String(200), nullable=False),
        sa.Column("regla_precio", sa.Text(), nullable=True),
        sa.Column("activo", sa.Boolean(), nullable=False, server_default=sa.text("1")),
    )
    op.create_index(
        "ix_opciones_servicio_servicio_id",
        "opciones_servicio",
        ["servicio_id"],
        unique=False,
    )
    op.create_unique_constraint(
        "uq_opcion_desc_por_servicio",
        "opciones_servicio",
        ["servicio_id", "descripcion"],
    )

    # 2) Sembrar opción 'General' por servicio con la antigua regla_precio
    op.execute(
        """
        INSERT INTO opciones_servicio (servicio_id, descripcion, regla_precio, activo)
        SELECT s.id, 'General', s.regla_precio, s.activo
        FROM servicio AS s
        """
    )

    # 3) tipo_servicio_recurso: nueva FK a opciones_servicio
    op.add_column(
        "tipo_servicio_recurso",
        sa.Column("opcion_servicio_id", mssql.UNIQUEIDENTIFIER, nullable=True),
    )

    # Vincular a la opción 'General'
    op.execute(
        """
        UPDATE tsr
        SET opcion_servicio_id = os.id
        FROM tipo_servicio_recurso tsr
        JOIN opciones_servicio os
          ON os.servicio_id = tsr.tipo_servicio_id
         AND os.descripcion = 'General'
        """
    )

    # Quitar la FK antigua (si existiera)
    bind = op.get_bind()
    fkname = bind.execute(text("""
        SELECT fk.name
        FROM sys.foreign_keys fk
        JOIN sys.foreign_key_columns fkc ON fk.object_id = fkc.constraint_object_id
        JOIN sys.columns c ON fkc.parent_object_id = c.object_id AND fkc.parent_column_id = c.column_id
        JOIN sys.tables t ON t.object_id = fk.parent_object_id
        WHERE t.name = 'tipo_servicio_recurso' AND c.name = 'tipo_servicio_id'
    """)).scalar()
    if fkname:
        op.execute(sa.text(f"ALTER TABLE tipo_servicio_recurso DROP CONSTRAINT [{fkname}]"))

    # Si existe un índice previo sobre opcion_servicio_id (de intentos previos), drop defensivo
    op.execute("""
IF EXISTS (SELECT 1
          FROM sys.indexes
          WHERE name = 'ix_tsr_opcion_servicio_id'
            AND object_id = OBJECT_ID('tipo_servicio_recurso'))
    DROP INDEX ix_tsr_opcion_servicio_id ON tipo_servicio_recurso;
""")

    # Quitar columna antigua y fijar NOT NULL a la nueva + crear FK
    with op.batch_alter_table("tipo_servicio_recurso") as batch:
        # Puede que no exista en algunos entornos; sólo dropear si existe
        col_tsr_exists = bind.execute(text("""
            SELECT 1
            FROM sys.columns
            WHERE object_id = OBJECT_ID('tipo_servicio_recurso')
              AND name = 'tipo_servicio_id'
        """)).scalar() is not None
        if col_tsr_exists:
            batch.drop_column("tipo_servicio_id")

        batch.alter_column(
            "opcion_servicio_id",
            existing_type=mssql.UNIQUEIDENTIFIER,
            nullable=False,
        )
        batch.create_foreign_key(
            "fk_tsr_opcion_servicio",
            "opciones_servicio",
            ["opcion_servicio_id"],
            ["id"],
            ondelete="CASCADE",
        )

    # Crear el índice AHORA (tras el ALTER COLUMN)
    op.create_index(
        "ix_tsr_opcion_servicio_id",
        "tipo_servicio_recurso",
        ["opcion_servicio_id"],
        unique=False,
    )

    # 4) Servicio: fechas nuevas + eliminar columnas trasladadas (sólo si existen)
    #    Nota: usar comprobación previa porque batch.drop_column falla si la columna no existe,
    #    y la excepción aparece al flush (fuera del try/except).
    col_regla_exists = bind.execute(text("""
        SELECT 1 FROM sys.columns
        WHERE object_id = OBJECT_ID('servicio') AND name = 'regla_precio'
    """)).scalar() is not None
    col_opciones_exists = bind.execute(text("""
        SELECT 1 FROM sys.columns
        WHERE object_id = OBJECT_ID('servicio') AND name = 'opciones_disponibles'
    """)).scalar() is not None
    col_repetir_exists = bind.execute(text("""
        SELECT 1 FROM sys.columns
        WHERE object_id = OBJECT_ID('servicio') AND name = 'repetir_cada'
    """)).scalar() is not None

    with op.batch_alter_table("servicio") as batch:
        batch.add_column(sa.Column("fecha_inicio", sa.Date(), nullable=True))
        batch.add_column(sa.Column("fecha_fin", sa.Date(), nullable=True))
        if col_regla_exists:
            batch.drop_column("regla_precio")
        if col_opciones_exists:
            batch.drop_column("opciones_disponibles")
        if col_repetir_exists:
            batch.drop_column("repetir_cada")


def downgrade() -> None:
    # 1) Servicio: restaurar columnas antiguas, quitar fechas
    with op.batch_alter_table("servicio") as batch:
        batch.add_column(sa.Column("regla_precio", sa.Text(), nullable=True))
        batch.add_column(sa.Column("opciones_disponibles", sa.Text(), nullable=True))
        # 'repetir_cada' puede no ser necesaria; la restauramos por compatibilidad
        batch.add_column(sa.Column("repetir_cada", sa.Text(), nullable=True))
        try:
            batch.drop_column("fecha_fin")
        except Exception:
            pass
        try:
            batch.drop_column("fecha_inicio")
        except Exception:
            pass

    # 2) tipo_servicio_recurso: volver a FK a servicio
    op.add_column(
        "tipo_servicio_recurso",
        sa.Column("tipo_servicio_id", mssql.UNIQUEIDENTIFIER, nullable=True),
    )

    op.execute(
        """
        UPDATE tsr
        SET tipo_servicio_id = os.servicio_id
        FROM tipo_servicio_recurso tsr
        JOIN opciones_servicio os ON os.id = tsr.opcion_servicio_id
        """
    )

    with op.batch_alter_table("tipo_servicio_recurso") as batch:
        batch.create_foreign_key(
            "fk_tsr_servicio",
            "servicio",
            ["tipo_servicio_id"],
            ["id"],
            ondelete="NO ACTION",
        )
        batch.alter_column("tipo_servicio_id", nullable=False)

    with op.batch_alter_table("tipo_servicio_recurso") as batch:
        try:
            batch.drop_constraint("fk_tsr_opcion_servicio", type_="foreignkey")
        except Exception:
            pass

    try:
        op.drop_index("ix_tsr_opcion_servicio_id", table_name="tipo_servicio_recurso")
    except Exception:
        pass

    with op.batch_alter_table("tipo_servicio_recurso") as batch:
        try:
            batch.drop_column("opcion_servicio_id")
        except Exception:
            pass

    # 3) Eliminar índices/tabla de opciones
    try:
        op.drop_constraint("uq_opcion_desc_por_servicio", "opciones_servicio", type_="unique")
    except Exception:
        pass
    try:
        op.drop_index("ix_opciones_servicio_servicio_id", table_name="opciones_servicio")
    except Exception:
        pass
    op.drop_table("opciones_servicio")
