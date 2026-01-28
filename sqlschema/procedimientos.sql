SET ANSI_NULLS ON;
GO
SET QUOTED_IDENTIFIER ON;
GO

/***********************************************************************
  Procedimiento: dbo.sp_PurgeUserDataByEmpresaContacto
  Purga un usuario en una empresa (por dominio) localizado por email
  o teléfono, eliminando TODO lo relacionado con el usuario:
  chats, sesiones, cuotas, accesos, direcciones, contactos, cuentas,
  canales, órdenes y el propio registro del usuario.
************************************************************************/
CREATE OR ALTER PROCEDURE dbo.sp_PurgeUserDataByEmpresaContacto
    @EmpresaDominio   NVARCHAR(100),
    @Contacto         NVARCHAR(255)  -- email o teléfono
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    DECLARE
        @EmpresaId       UNIQUEIDENTIFIER,
        @UserId          UNIQUEIDENTIFIER,
        @contactoLower   NVARCHAR(255),
        @telDigits       NVARCHAR(255);

    IF @EmpresaDominio IS NULL OR LTRIM(RTRIM(@EmpresaDominio)) = ''
    BEGIN
        THROW 50010, 'EmpresaDominio requerido.', 1;
    END;

    IF @Contacto IS NULL OR LTRIM(RTRIM(@Contacto)) = ''
    BEGIN
        THROW 50011, 'Contacto (email/teléfono) requerido.', 1;
    END;

    SELECT @EmpresaId = e.id
    FROM dbo.empresa AS e
    WHERE e.dominio = @EmpresaDominio;

    IF @EmpresaId IS NULL
    BEGIN
        THROW 50012, 'Empresa no encontrada para el dominio especificado.', 1;
    END;

    SET @contactoLower = LOWER(LTRIM(RTRIM(@Contacto)));
    -- normaliza teléfono quitando +, espacios, guiones, paréntesis
    SET @telDigits = REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(@contactoLower, '+', ''), ' ', ''), '-', ''), '(', ''), ')', '');

    -- Localiza usuario por email, teléfono_contacto o usuarios_canal.canal_id
    SELECT TOP (1) @UserId = u.id
    FROM dbo.[user] AS u
    LEFT JOIN dbo.usuarios_canal AS uc
        ON uc.user_id = u.id
        AND uc.empresa_id = u.empresa_id
    WHERE u.empresa_id = @EmpresaId
      AND (
            LOWER(ISNULL(u.email, '')) = @contactoLower
         OR REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(ISNULL(u.telefono_contacto, ''), '+', ''), ' ', ''), '-', ''), '(', ''), ')', '') = @telDigits
         OR LOWER(ISNULL(uc.canal_id, '')) = @contactoLower
         OR REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(ISNULL(uc.canal_id, ''), '+', ''), ' ', ''), '-', ''), '(', ''), ')', '') = @telDigits
      )
    ORDER BY u.id; -- determinista

    IF @UserId IS NULL
    BEGIN
        THROW 50013, 'Usuario no encontrado para el contacto en la empresa indicada.', 1;
    END;

    BEGIN TRY
        BEGIN TRAN;

        -- Cuentas del usuario en la empresa
        DECLARE @Cuentas TABLE (id UNIQUEIDENTIFIER PRIMARY KEY);
        INSERT INTO @Cuentas (id)
        SELECT c.id
        FROM dbo.contacto AS ct
        INNER JOIN dbo.cuenta AS c ON c.id = ct.cuenta_id
        WHERE ct.user_id = @UserId
          AND c.empresa_id = @EmpresaId;

        -- Órdenes vinculadas al usuario o a sus cuentas en esta empresa
        DECLARE @Ordenes TABLE (id UNIQUEIDENTIFIER PRIMARY KEY);
        INSERT INTO @Ordenes (id)
        SELECT o.id
        FROM dbo.orden_servicio AS o
        WHERE o.empresa_id = @EmpresaId
          AND (
                o.user_id = @UserId
             OR o.cuenta_id IN (SELECT id FROM @Cuentas)
          );

        DELETE FROM dbo.servicio_asignado WHERE orden_id IN (SELECT id FROM @Ordenes);
        DELETE FROM dbo.detalle_orden_servicio WHERE orden_id IN (SELECT id FROM @Ordenes);
        DELETE FROM dbo.orden_servicio WHERE id IN (SELECT id FROM @Ordenes);

        -- Borrado cascada manual para cuentas del usuario
        DECLARE @DeletedDir INT = 0;

        DELETE cl
        FROM dbo.cuotas_comunidad_lineas AS cl
        INNER JOIN dbo.cuotas_comunidad AS cc ON cc.id = cl.cuota_id
        WHERE cc.cuenta_id IN (SELECT id FROM @Cuentas);

        DELETE FROM dbo.cuotas_comunidad
        WHERE cuenta_id IN (SELECT id FROM @Cuentas);

        -- Eliminar accesos asociados a direcciones del usuario (FK acceso->direccion)
        DELETE a
        FROM dbo.acceso a
        WHERE a.direccion_id IN (
            SELECT d.id
            FROM dbo.direccion d
            WHERE d.cuenta_id IN (SELECT id FROM @Cuentas)
        );

        -- Eliminar accesos creados/gestionados por el usuario
        DELETE FROM dbo.acceso
        WHERE created_by = @UserId OR managed_by = @UserId;

        DELETE FROM dbo.direccion
        WHERE cuenta_id IN (SELECT id FROM @Cuentas);
        SET @DeletedDir = @DeletedDir + @@ROWCOUNT;

        DELETE FROM dbo.contacto
        WHERE cuenta_id IN (SELECT id FROM @Cuentas)
           OR user_id = @UserId;

        DELETE FROM dbo.cuenta
        WHERE id IN (SELECT id FROM @Cuentas);

        -- Chats y sesiones del usuario en la empresa
        IF OBJECT_ID('tempdb..#Sessions') IS NOT NULL
            DROP TABLE #Sessions;

        CREATE TABLE #Sessions (
            id UNIQUEIDENTIFIER NOT NULL PRIMARY KEY
        );

        INSERT INTO #Sessions (id)
        SELECT cs.id
        FROM dbo.chatsession cs
        WHERE cs.empresa_id = @EmpresaId
          AND (
                cs.user_id = @UserId
             OR LOWER(ISNULL(cs.canal_id, '')) = @contactoLower
             OR REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(ISNULL(cs.canal_id, ''), '+', ''), ' ', ''), '-', ''), '(', ''), ')', '') = @telDigits
          );

        -- Completar desde chatmessage si existen columnas user_id/canal_id
        DECLARE @cm_has_user  BIT = CASE WHEN COL_LENGTH('dbo.chatmessage','user_id')  IS NULL THEN 0 ELSE 1 END;
        DECLARE @cm_has_canal BIT = CASE WHEN COL_LENGTH('dbo.chatmessage','canal_id') IS NULL THEN 0 ELSE 1 END;

        IF (@cm_has_user = 1 OR @cm_has_canal = 1)
        BEGIN
            DECLARE @sql_add NVARCHAR(MAX) = N'
INSERT INTO #Sessions (id)
SELECT DISTINCT cm.session_id
FROM dbo.chatmessage cm
JOIN dbo.chatsession cs ON cs.id = cm.session_id
WHERE cm.session_id IS NOT NULL
  AND cs.empresa_id = @EmpresaId
  AND NOT EXISTS (SELECT 1 FROM #Sessions s WHERE s.id = cm.session_id)
';

            IF @cm_has_user = 1
            BEGIN
                SET @sql_add += N'  AND cm.user_id = @UserId
';
            END
            ELSE IF @cm_has_canal = 1
            BEGIN
                SET @sql_add += N'  AND (
        LOWER(ISNULL(cm.canal_id, '''')) = @contactoLower
     OR REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(ISNULL(cm.canal_id, ''''), ''+'', ''''), '' '', ''''), ''-'', ''''), ''('', ''''), '')'', '''') = @telDigits
  )
';
            END

            EXEC sp_executesql
                @sql_add,
                N'@EmpresaId UNIQUEIDENTIFIER, @UserId UNIQUEIDENTIFIER, @contactoLower NVARCHAR(255), @telDigits NVARCHAR(255)',
                @EmpresaId=@EmpresaId, @UserId=@UserId, @contactoLower=@contactoLower, @telDigits=@telDigits;
        END

        DELETE cm
        FROM dbo.chatmessage AS cm
        INNER JOIN #Sessions AS s ON s.id = cm.session_id;

        DELETE se
        FROM dbo.sesiones se
        INNER JOIN #Sessions AS s ON s.id = se.session_id;

        DELETE cs
        FROM dbo.chatsession cs
        INNER JOIN #Sessions AS s ON s.id = cs.id;

        DECLARE @SessionsDeleted INT = (SELECT COUNT(*) FROM #Sessions);

        -- Canales del usuario en esa empresa
        DELETE FROM dbo.usuarios_canal
        WHERE user_id = @UserId
          AND empresa_id = @EmpresaId;

        -- Registros relacionados directamente con el usuario
        DELETE FROM dbo.help_request
        WHERE empresa_id = @EmpresaId
          AND (user_id = @UserId OR updated_by_id = @UserId);

        DELETE FROM dbo.scheduled_event
        WHERE empresa_id = @EmpresaId
          AND user_id = @UserId;

        DELETE FROM dbo.item
        WHERE owner_id = @UserId;

        -- Finalmente, elimina el usuario
        DELETE FROM dbo.[user]
        WHERE id = @UserId
          AND empresa_id = @EmpresaId;

        COMMIT TRAN;

        SELECT
            EmpresaId        = @EmpresaId,
            UserId           = @UserId,
            CuentasEliminadas= (SELECT COUNT(*) FROM @Cuentas),
            SessionsEliminadas = @SessionsDeleted,
            OrdenesEliminadas  = (SELECT COUNT(*) FROM @Ordenes),
            DireccionesEliminadas = @DeletedDir;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0 ROLLBACK TRAN;
        THROW;
    END CATCH
END;
GO
