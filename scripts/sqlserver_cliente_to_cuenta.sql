-- Renombrado de Cliente -> Cuenta en SQL Server
-- Ejecutar con backup previo y dentro de ventana de mantenimiento.
-- El script asume claves en mayúsculas/lower según se declararon; ajusta nombres de constraints/índices si difieren.
BEGIN TRY
    BEGIN TRAN;

    -------------------------------------------------------------------------
    -- 1) Renombrar tabla principal
    -------------------------------------------------------------------------
    IF OBJECT_ID('dbo.cliente', 'U') IS NOT NULL
       AND OBJECT_ID('dbo.cuenta', 'U') IS NULL
    BEGIN
        EXEC sp_rename 'dbo.cliente', 'cuenta';
    END

    -------------------------------------------------------------------------
    -- 1c) Renombrar tabla direccion_cliente -> direccion
    -------------------------------------------------------------------------
    IF OBJECT_ID('dbo.direccion_cliente', 'U') IS NOT NULL
       AND OBJECT_ID('dbo.direccion', 'U') IS NULL
    BEGIN
        EXEC sp_rename 'dbo.direccion_cliente', 'direccion';
    END

    -------------------------------------------------------------------------
    -- 1b) Renombrar columna tipo_cliente -> tipo_cuenta en tabla cuenta
    -------------------------------------------------------------------------
    IF COL_LENGTH('dbo.cuenta', 'tipo_cliente') IS NOT NULL
       AND COL_LENGTH('dbo.cuenta', 'tipo_cuenta') IS NULL
    BEGIN
        EXEC sp_rename 'dbo.cuenta.tipo_cliente', 'tipo_cuenta', 'COLUMN';
    END

    -------------------------------------------------------------------------
    -- 2) Eliminar FKs existentes que usen cliente_id (se recrean luego)
    -------------------------------------------------------------------------
    DECLARE @dropFk NVARCHAR(MAX) = N'';
    SELECT @dropFk = @dropFk + N'ALTER TABLE ' + QUOTENAME(s.name) + '.' + QUOTENAME(t.name) +
           N' DROP CONSTRAINT ' + QUOTENAME(fk.name) + N';' + CHAR(10)
    FROM sys.foreign_keys fk
    JOIN sys.foreign_key_columns fkc ON fk.object_id = fkc.constraint_object_id
    JOIN sys.tables t ON fk.parent_object_id = t.object_id
    JOIN sys.schemas s ON t.schema_id = s.schema_id
    JOIN sys.columns c ON c.object_id = t.object_id AND c.column_id = fkc.parent_column_id
    WHERE c.name = 'cliente_id';

    IF LEN(@dropFk) > 0
        EXEC sp_executesql @dropFk;

    -------------------------------------------------------------------------
    -- 3) Renombrar columnas cliente_id -> cuenta_id
    -------------------------------------------------------------------------
    IF COL_LENGTH('dbo.contacto', 'cliente_id') IS NOT NULL
       AND COL_LENGTH('dbo.contacto', 'cuenta_id') IS NULL
        EXEC sp_rename 'dbo.contacto.cliente_id', 'cuenta_id', 'COLUMN';

    IF COL_LENGTH('dbo.direccion', 'cliente_id') IS NOT NULL
       AND COL_LENGTH('dbo.direccion', 'cuenta_id') IS NULL
        EXEC sp_rename 'dbo.direccion.cliente_id', 'cuenta_id', 'COLUMN';

    IF COL_LENGTH('dbo.orden_servicio', 'cliente_id') IS NOT NULL
       AND COL_LENGTH('dbo.orden_servicio', 'cuenta_id') IS NULL
        EXEC sp_rename 'dbo.orden_servicio.cliente_id', 'cuenta_id', 'COLUMN';

    IF COL_LENGTH('dbo.cuotas_comunidad', 'cliente_id') IS NOT NULL
       AND COL_LENGTH('dbo.cuotas_comunidad', 'cuenta_id') IS NULL
        EXEC sp_rename 'dbo.cuotas_comunidad.cliente_id', 'cuenta_id', 'COLUMN';

    -------------------------------------------------------------------------
    -- 4) Recrear FKs apuntando a cuenta(id)
    -------------------------------------------------------------------------
    -- Ajusta los nombres si tu naming standard difiere
    -- (Re)crear FKs apuntando a cuenta(id), eliminando si ya existen
    IF COL_LENGTH('dbo.contacto', 'cuenta_id') IS NOT NULL
    BEGIN
        IF OBJECT_ID('dbo.FK_contacto_cuenta', 'F') IS NOT NULL
            ALTER TABLE dbo.contacto DROP CONSTRAINT FK_contacto_cuenta;
        ALTER TABLE dbo.contacto WITH CHECK ADD CONSTRAINT FK_contacto_cuenta
            FOREIGN KEY (cuenta_id) REFERENCES dbo.cuenta(id);
    END

    IF COL_LENGTH('dbo.direccion', 'cuenta_id') IS NOT NULL
    BEGIN
        IF OBJECT_ID('dbo.FK_direccion_cliente_cuenta', 'F') IS NOT NULL
            ALTER TABLE dbo.direccion DROP CONSTRAINT FK_direccion_cliente_cuenta;
        IF OBJECT_ID('dbo.FK_direccion_cuenta', 'F') IS NOT NULL
            ALTER TABLE dbo.direccion DROP CONSTRAINT FK_direccion_cuenta;
        ALTER TABLE dbo.direccion WITH CHECK ADD CONSTRAINT FK_direccion_cuenta
            FOREIGN KEY (cuenta_id) REFERENCES dbo.cuenta(id);
    END

    IF COL_LENGTH('dbo.orden_servicio', 'cuenta_id') IS NOT NULL
    BEGIN
        IF OBJECT_ID('dbo.FK_orden_servicio_cuenta', 'F') IS NOT NULL
            ALTER TABLE dbo.orden_servicio DROP CONSTRAINT FK_orden_servicio_cuenta;
        ALTER TABLE dbo.orden_servicio WITH CHECK ADD CONSTRAINT FK_orden_servicio_cuenta
            FOREIGN KEY (cuenta_id) REFERENCES dbo.cuenta(id);
    END

    IF COL_LENGTH('dbo.cuotas_comunidad', 'cuenta_id') IS NOT NULL
    BEGIN
        IF OBJECT_ID('dbo.FK_cuotas_comunidad_cuenta', 'F') IS NOT NULL
            ALTER TABLE dbo.cuotas_comunidad DROP CONSTRAINT FK_cuotas_comunidad_cuenta;
        ALTER TABLE dbo.cuotas_comunidad WITH CHECK ADD CONSTRAINT FK_cuotas_comunidad_cuenta
            FOREIGN KEY (cuenta_id) REFERENCES dbo.cuenta(id);
    END

    -------------------------------------------------------------------------
    -- 5) Borrar columnas legacy cliente_id si aún existen
    --    (primero eliminar índices que dependan de ellas)
    -------------------------------------------------------------------------
    DECLARE @dropIdx NVARCHAR(MAX) = N'';
    SELECT @dropIdx = @dropIdx + N'
        DROP INDEX ' + QUOTENAME(i.name) + N' ON ' + QUOTENAME(s.name) + N'.' + QUOTENAME(t.name) + N';'
    FROM sys.indexes i
    JOIN sys.index_columns ic ON i.object_id = ic.object_id AND i.index_id = ic.index_id
    JOIN sys.columns c ON c.object_id = ic.object_id AND c.column_id = ic.column_id
    JOIN sys.tables t ON t.object_id = i.object_id
    JOIN sys.schemas s ON s.schema_id = t.schema_id
    WHERE c.name = 'cliente_id'
      AND i.is_hypothetical = 0
      AND i.is_disabled = 0;

    IF LEN(@dropIdx) > 0
        EXEC sp_executesql @dropIdx;

    IF COL_LENGTH('dbo.contacto', 'cliente_id') IS NOT NULL
       AND COL_LENGTH('dbo.contacto', 'cuenta_id') IS NOT NULL
        ALTER TABLE dbo.contacto DROP COLUMN cliente_id;

    IF COL_LENGTH('dbo.direccion', 'cliente_id') IS NOT NULL
       AND COL_LENGTH('dbo.direccion', 'cuenta_id') IS NOT NULL
        ALTER TABLE dbo.direccion DROP COLUMN cliente_id;

    IF COL_LENGTH('dbo.orden_servicio', 'cliente_id') IS NOT NULL
       AND COL_LENGTH('dbo.orden_servicio', 'cuenta_id') IS NOT NULL
        ALTER TABLE dbo.orden_servicio DROP COLUMN cliente_id;

    IF COL_LENGTH('dbo.cuotas_comunidad', 'cliente_id') IS NOT NULL
       AND COL_LENGTH('dbo.cuotas_comunidad', 'cuenta_id') IS NOT NULL
        ALTER TABLE dbo.cuotas_comunidad DROP COLUMN cliente_id;

    -------------------------------------------------------------------------
    -- 6) Renombrar índices que lleven cliente_id en el nombre (opcional/manual)
    -------------------------------------------------------------------------
    -- Ejemplo:
    -- EXEC sp_rename 'dbo.cuotas_comunidad.ix_cuotas_comunidad_cliente_id', 'ix_cuotas_comunidad_cuenta_id', 'INDEX';

    COMMIT TRAN;
END TRY
BEGIN CATCH
    IF @@TRANCOUNT > 0 ROLLBACK TRAN;
    THROW;
END CATCH;
