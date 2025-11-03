"""add sequence_and_trigger_for_orden_codigo

Revision ID: ebed5151ac44
Revises: 4cf5185855c2
Create Date: 2025-11-03 14:49:38.733960

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'ebed5151ac44'
down_revision = '4cf5185855c2'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1) Crear la SEQUENCE para el secuencial del código (global)
    op.execute("""
    CREATE SEQUENCE seq_orden_servicio_codigo
        AS INT
        START WITH 1
        INCREMENT BY 1;
    """)

    # 2) Asignar códigos a las órdenes EXISTENTES (codigo IS NULL)
    #    En orden por fecha_creacion ascendente (la más antigua primero).
    #    Formato: NNN-000001, donde NNN = 3 primeras letras del dominio en mayúsculas.
    op.execute("""
    ;WITH ordered AS (
        SELECT 
            os.id,
            e.dominio,
            ROW_NUMBER() OVER (
                ORDER BY os.fecha_creacion ASC, os.id ASC
            ) AS rn
        FROM orden_servicio os
        JOIN empresa e ON e.id = os.empresa_id
        WHERE os.codigo IS NULL
    )
    UPDATE os
    SET codigo =
        UPPER(LEFT(o.dominio, 3)) + N'-' +
        RIGHT(
            REPLICATE('0', 6) + CAST(o.rn AS NVARCHAR(20)),
            6
        )
    FROM orden_servicio os
    JOIN ordered o ON o.id = os.id;
    """)

    # 3) Ajustar la SEQUENCE para que continúe después del mayor número usado
    op.execute("""
    DECLARE @max_seq INT;
    SELECT @max_seq = MAX(CAST(RIGHT(os.codigo, 6) AS INT))
    FROM orden_servicio os
    WHERE os.codigo IS NOT NULL;

    IF @max_seq IS NULL
        SET @max_seq = 0;

    DECLARE @sql NVARCHAR(200);
    SET @sql = N'ALTER SEQUENCE seq_orden_servicio_codigo RESTART WITH '
               + CAST(@max_seq + 1 AS NVARCHAR(20));
    EXEC(@sql);
    """)


    # 4) Trigger para que FUTURAS inserciones rellenen el código automáticamente
    op.execute("""
    CREATE TRIGGER trg_orden_servicio_set_codigo
    ON orden_servicio
    AFTER INSERT
    AS
    BEGIN
        SET NOCOUNT ON;

        UPDATE os
        SET codigo =
            UPPER(LEFT(e.dominio, 3)) + N'-' +
            RIGHT(
                REPLICATE('0', 6)
                + CAST(NEXT VALUE FOR seq_orden_servicio_codigo AS NVARCHAR(20)),
                6
            )
        FROM orden_servicio os
        JOIN inserted i ON i.id = os.id
        JOIN empresa  e ON e.id = i.empresa_id
        WHERE os.codigo IS NULL;
    END;
    """)


def downgrade() -> None:
    # Borramos trigger y sequence (no tocamos los códigos ya escritos)
    op.execute("DROP TRIGGER trg_orden_servicio_set_codigo;")
    op.execute("DROP SEQUENCE seq_orden_servicio_codigo;")