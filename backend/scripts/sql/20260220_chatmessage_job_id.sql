-- chatmessage.job_id para batching por session_id + índice
-- SQL Server (dbo)

IF COL_LENGTH('dbo.chatmessage', 'job_id') IS NULL
BEGIN
    ALTER TABLE dbo.chatmessage
    ADD job_id UNIQUEIDENTIFIER NULL;
END;

IF NOT EXISTS (
    SELECT 1
    FROM sys.indexes
    WHERE name = 'ix_chatmessage_session_job_created'
      AND object_id = OBJECT_ID('dbo.chatmessage')
)
BEGIN
    CREATE NONCLUSTERED INDEX ix_chatmessage_session_job_created
        ON dbo.chatmessage (session_id, job_id, created_at);
END;
