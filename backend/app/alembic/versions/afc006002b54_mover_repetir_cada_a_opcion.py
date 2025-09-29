"""mover_repetir_cada_a_opcion

Revision ID: afc006002b54
Revises: b4562c9b7716
Create Date: 2025-09-22 09:23:55.717427

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'afc006002b54'
down_revision = 'b4562c9b7716'
branch_labels = None
depends_on = None


def upgrade():
    # 1) Añadir la columna en opciones_servicio
    op.add_column(
        "opciones_servicio",
        sa.Column("repetir_cada", sa.Integer(), nullable=True)
    )

    # 2) Copiar datos servicio -> opciones (T-SQL)
    op.execute("""
        UPDATE o
        SET o.repetir_cada = s.repetir_cada
        FROM opciones_servicio AS o
        INNER JOIN servicio AS s ON o.servicio_id = s.id
        WHERE s.repetir_cada IS NOT NULL;
    """)

    # 3) (Opcional pero recomendable) crear la misma check constraint en opciones_servicio
    #    Ajusta el nombre si usas convención distinta
    op.execute("""
        ALTER TABLE opciones_servicio
        ADD CONSTRAINT ck_opciones_servicio_repetir_cada_pos
        CHECK (repetir_cada IS NULL OR repetir_cada > 0);
    """)

    # 4) En servicio: soltar primero constraints que dependan de la columna y luego eliminar la columna

    # 4a) Soltar check constraint conocida por nombre
    op.execute("""
        IF EXISTS (
            SELECT 1
            FROM sys.check_constraints
            WHERE name = 'ck_servicio_repetir_cada_pos'
              AND parent_object_id = OBJECT_ID('servicio')
        )
        ALTER TABLE servicio DROP CONSTRAINT ck_servicio_repetir_cada_pos;
    """)

    # 4b) Soltar default constraint autogenerada (si la hubiera) sobre la columna repetir_cada
    op.execute("""
            DECLARE @df sysname;
            SELECT @df = dc.name
            FROM sys.default_constraints dc
            JOIN sys.columns c
            ON c.default_object_id = dc.object_id
            AND c.object_id = dc.parent_object_id
            WHERE dc.parent_object_id = OBJECT_ID('servicio')
            AND c.name = 'repetir_cada';

            IF @df IS NOT NULL
            BEGIN
                DECLARE @sql nvarchar(4000);
                SET @sql = N'ALTER TABLE servicio DROP CONSTRAINT ' + QUOTENAME(@df) + N';';
                EXEC sp_executesql @sql;
            END
    """)

    # 4c) Ahora sí, eliminar la columna
    op.drop_column("servicio", "repetir_cada")


def downgrade():
    # 1) Volver a crear la columna en servicio
    op.add_column(
        "servicio",
        sa.Column("repetir_cada", sa.Integer(), nullable=True)
    )

    # 2) Recrear la check constraint original en servicio
    op.execute("""
        ALTER TABLE servicio
        ADD CONSTRAINT ck_servicio_repetir_cada_pos
        CHECK (repetir_cada IS NULL OR repetir_cada > 0);
    """)

    # 3) Copiar valor representativo de opciones -> servicio (ej. MAX)
    op.execute("""
        UPDATE s
        SET s.repetir_cada = x.repetir_cada
        FROM servicio AS s
        INNER JOIN (
            SELECT servicio_id, MAX(repetir_cada) AS repetir_cada
            FROM opciones_servicio
            WHERE repetir_cada IS NOT NULL
            GROUP BY servicio_id
        ) AS x ON s.id = x.servicio_id;
    """)

    # 4) Quitar la check constraint y la columna en opciones_servicio
    op.execute("""
        IF EXISTS (
            SELECT 1
            FROM sys.check_constraints
            WHERE name = 'ck_opciones_servicio_repetir_cada_pos'
              AND parent_object_id = OBJECT_ID('opciones_servicio')
        )
        ALTER TABLE opciones_servicio DROP CONSTRAINT ck_opciones_servicio_repetir_cada_pos;
    """)
    op.drop_column("opciones_servicio", "repetir_cada")
