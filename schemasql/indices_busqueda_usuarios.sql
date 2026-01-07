-- Índices sugeridos para acelerar la búsqueda de usuarios por nombre/email/teléfono y canal
-- (usados en GET /users con parámetro q).

-- Email por empresa
IF NOT EXISTS (
    SELECT 1 FROM sys.indexes WHERE name = 'IX_user_empresa_email' AND object_id = OBJECT_ID('dbo.[user]')
)
CREATE NONCLUSTERED INDEX IX_user_empresa_email
    ON dbo.[user] (empresa_id, email);
GO

-- Teléfono de contacto por empresa
IF NOT EXISTS (
    SELECT 1 FROM sys.indexes WHERE name = 'IX_user_empresa_tel' AND object_id = OBJECT_ID('dbo.[user]')
)
CREATE NONCLUSTERED INDEX IX_user_empresa_tel
    ON dbo.[user] (empresa_id, telefono_contacto);
GO

-- Canal (email/teléfono) por empresa, incluyendo user_id para resolver rápido
IF NOT EXISTS (
    SELECT 1 FROM sys.indexes WHERE name = 'IX_usuarios_canal_empresa_canal' AND object_id = OBJECT_ID('dbo.usuarios_canal')
)
CREATE NONCLUSTERED INDEX IX_usuarios_canal_empresa_canal
    ON dbo.usuarios_canal (empresa_id, canal_id)
    INCLUDE (user_id);
GO
