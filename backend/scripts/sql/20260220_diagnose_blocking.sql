SET NOCOUNT ON;

-- 1) Requests activas con espera/bloqueo
SELECT
    r.session_id,
    r.status,
    r.command,
    r.blocking_session_id,
    r.wait_type,
    r.wait_time AS wait_time_ms,
    r.wait_resource,
    r.cpu_time,
    r.total_elapsed_time AS elapsed_ms,
    DB_NAME(r.database_id) AS database_name,
    s.host_name,
    s.program_name,
    s.login_name,
    SUBSTRING(t.text, (r.statement_start_offset / 2) + 1,
        ((CASE r.statement_end_offset WHEN -1 THEN DATALENGTH(t.text) ELSE r.statement_end_offset END - r.statement_start_offset) / 2) + 1
    ) AS running_statement,
    t.text AS batch_text
FROM sys.dm_exec_requests r
JOIN sys.dm_exec_sessions s ON s.session_id = r.session_id
OUTER APPLY sys.dm_exec_sql_text(r.sql_handle) t
WHERE r.session_id <> @@SPID
ORDER BY r.blocking_session_id DESC, r.wait_time DESC;

-- 2) Cadena simple bloqueador -> bloqueado
SELECT
    wt.session_id AS blocked_session_id,
    wt.blocking_session_id,
    wt.wait_type,
    wt.wait_duration_ms,
    wt.resource_description,
    bs.host_name AS blocked_host,
    bs.program_name AS blocked_program,
    bls.host_name AS blocker_host,
    bls.program_name AS blocker_program
FROM sys.dm_os_waiting_tasks wt
LEFT JOIN sys.dm_exec_sessions bs ON bs.session_id = wt.session_id
LEFT JOIN sys.dm_exec_sessions bls ON bls.session_id = wt.blocking_session_id
WHERE wt.blocking_session_id IS NOT NULL
ORDER BY wt.wait_duration_ms DESC;

-- 3) Locks relevantes por sesión (útil para entender recursos en conflicto)
SELECT
    tl.request_session_id AS session_id,
    tl.resource_type,
    tl.resource_database_id,
    DB_NAME(tl.resource_database_id) AS database_name,
    tl.resource_associated_entity_id,
    tl.request_mode,
    tl.request_status
FROM sys.dm_tran_locks tl
WHERE tl.request_session_id IN (
    SELECT DISTINCT session_id FROM sys.dm_exec_requests WHERE session_id <> @@SPID
    UNION
    SELECT DISTINCT blocking_session_id FROM sys.dm_exec_requests WHERE blocking_session_id > 0
)
ORDER BY tl.request_session_id, tl.resource_type, tl.request_mode;

-- 4) Transacciones abiertas por sesión
SELECT
    st.session_id,
    at.transaction_id,
    at.name AS transaction_name,
    at.transaction_begin_time,
    at.transaction_state,
    at.transaction_type
FROM sys.dm_tran_session_transactions st
JOIN sys.dm_tran_active_transactions at ON at.transaction_id = st.transaction_id
ORDER BY at.transaction_begin_time;
