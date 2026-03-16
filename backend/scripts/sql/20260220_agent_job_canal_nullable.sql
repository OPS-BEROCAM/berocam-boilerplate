-- Hace opcional agent_job.canal para soportar multicanalidad sin acoplar el job a un canal fijo.
-- Si existe un índice dependiente (ej. IX_agent_job_empresa_session_created), lo recrea tras el ALTER.

DECLARE @table_id INT = OBJECT_ID('dbo.agent_job');
DECLARE @idx_name SYSNAME = N'IX_agent_job_empresa_session_created';
DECLARE @recreate_sql NVARCHAR(MAX) = NULL;

IF @table_id IS NOT NULL
   AND COL_LENGTH('dbo.agent_job', 'canal') IS NOT NULL
   AND EXISTS (
       SELECT 1
       FROM sys.columns
       WHERE object_id = @table_id
         AND name = 'canal'
         AND is_nullable = 0
   )
BEGIN
    -- Captura definición del índice para recrearlo luego.
    IF EXISTS (
        SELECT 1
        FROM sys.indexes
        WHERE object_id = @table_id
          AND name = @idx_name
    )
    BEGIN
        DECLARE @keys NVARCHAR(MAX) = N'';
        DECLARE @includes NVARCHAR(MAX) = N'';

        SELECT
            @keys = STUFF((
                SELECT
                    N', ' + QUOTENAME(c.name) +
                    CASE WHEN ic.is_descending_key = 1 THEN N' DESC' ELSE N' ASC' END
                FROM sys.index_columns ic
                JOIN sys.columns c
                  ON c.object_id = ic.object_id
                 AND c.column_id = ic.column_id
                JOIN sys.indexes i2
                  ON i2.object_id = ic.object_id
                 AND i2.index_id = ic.index_id
                WHERE i2.object_id = @table_id
                  AND i2.name = @idx_name
                  AND ic.key_ordinal > 0
                ORDER BY ic.key_ordinal
                FOR XML PATH(''), TYPE
            ).value('.', 'NVARCHAR(MAX)'), 1, 2, N''),
            @includes = STUFF((
                SELECT
                    N', ' + QUOTENAME(c.name)
                FROM sys.index_columns ic
                JOIN sys.columns c
                  ON c.object_id = ic.object_id
                 AND c.column_id = ic.column_id
                JOIN sys.indexes i2
                  ON i2.object_id = ic.object_id
                 AND i2.index_id = ic.index_id
                WHERE i2.object_id = @table_id
                  AND i2.name = @idx_name
                  AND ic.is_included_column = 1
                ORDER BY ic.index_column_id
                FOR XML PATH(''), TYPE
            ).value('.', 'NVARCHAR(MAX)'), 1, 2, N'')
        FROM sys.indexes i
        WHERE i.object_id = @table_id
          AND i.name = @idx_name;

        SELECT @recreate_sql =
            N'CREATE ' +
            CASE WHEN i.is_unique = 1 THEN N'UNIQUE ' ELSE N'' END +
            i.type_desc + N' INDEX ' + QUOTENAME(i.name) +
            N' ON dbo.agent_job (' + @keys + N')' +
            CASE WHEN @includes <> N'' THEN N' INCLUDE (' + @includes + N')' ELSE N'' END +
            CASE WHEN i.has_filter = 1 THEN N' WHERE ' + i.filter_definition ELSE N'' END + N';'
        FROM sys.indexes i
        WHERE i.object_id = @table_id
          AND i.name = @idx_name;

        DROP INDEX IX_agent_job_empresa_session_created ON dbo.agent_job;
    END;

    ALTER TABLE dbo.agent_job
    ALTER COLUMN canal VARCHAR(16) NULL;

    IF @recreate_sql IS NOT NULL
    BEGIN
        EXEC sp_executesql @recreate_sql;
    END;
END;
