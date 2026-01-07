SET ANSI_NULLS ON;
GO
SET QUOTED_IDENTIFIER ON;
GO

/***********************************************************************
  Procedimiento: dbo.sp_PurgeUserDataByEmpresaContacto
  Limpia un usuario en una empresa (por dominio) localizado por email
  o teléfono, eliminando todo su histórico (chats, sesiones, cuotas,
  direcciones, contactos, cuentas secundarias, canales) y dejando sólo
  la cuenta principal sincronizada con los datos actuales del usuario.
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
        @CuentaKeep      UNIQUEIDENTIFIER,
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

        -- Cuenta principal a conservar (prioriza is_principal)
        SELECT TOP (1) @CuentaKeep = c.id
        FROM dbo.contacto AS ct
        INNER JOIN dbo.cuenta AS c ON c.id = ct.cuenta_id
        WHERE ct.user_id = @UserId
          AND c.empresa_id = @EmpresaId
        ORDER BY c.is_principal DESC, c.fecha_alta ASC, c.id;

        -- Cuentas a eliminar (todas menos la que se conserva, si existe)
        DECLARE @CuentasDel TABLE (id UNIQUEIDENTIFIER PRIMARY KEY);
        INSERT INTO @CuentasDel (id)
        SELECT c.id
        FROM dbo.contacto AS ct
        INNER JOIN dbo.cuenta AS c ON c.id = ct.cuenta_id
        WHERE ct.user_id = @UserId
          AND c.empresa_id = @EmpresaId
          AND (@CuentaKeep IS NULL OR c.id <> @CuentaKeep);

        -- Órdenes vinculadas al usuario o a sus cuentas en esta empresa
        DECLARE @Ordenes TABLE (id UNIQUEIDENTIFIER PRIMARY KEY);
        INSERT INTO @Ordenes (id)
        SELECT o.id
        FROM dbo.orden_servicio AS o
        WHERE o.empresa_id = @EmpresaId
          AND (
                o.user_id = @UserId
             OR o.cuenta_id IN (SELECT id FROM @CuentasDel)
             OR (@CuentaKeep IS NOT NULL AND o.cuenta_id = @CuentaKeep)
          );

        DELETE FROM dbo.servicio_asignado WHERE orden_id IN (SELECT id FROM @Ordenes);
        DELETE FROM dbo.detalle_orden_servicio WHERE orden_id IN (SELECT id FROM @Ordenes);
        DELETE FROM dbo.orden_servicio WHERE id IN (SELECT id FROM @Ordenes);

        -- Borrado cascada manual para cuentas eliminadas
        DECLARE @DeletedDir INT = 0, @DeletedDirKeep INT = 0;

        DELETE cl
        FROM dbo.cuotas_comunidad_lineas AS cl
        INNER JOIN dbo.cuotas_comunidad AS cc ON cc.id = cl.cuota_id
        WHERE cc.cuenta_id IN (SELECT id FROM @CuentasDel);

        DELETE FROM dbo.cuotas_comunidad
        WHERE cuenta_id IN (SELECT id FROM @CuentasDel);

        DELETE FROM dbo.direccion
        WHERE cuenta_id IN (SELECT id FROM @CuentasDel);
        SET @DeletedDir = @DeletedDir + @@ROWCOUNT;

        DELETE FROM dbo.contacto
        WHERE cuenta_id IN (SELECT id FROM @CuentasDel)
           OR (user_id = @UserId AND (@CuentaKeep IS NULL OR cuenta_id <> @CuentaKeep));

        DELETE FROM dbo.cuenta
        WHERE id IN (SELECT id FROM @CuentasDel);

        -- Chats y sesiones del usuario en la empresa
        DECLARE @Sessions TABLE (id UNIQUEIDENTIFIER PRIMARY KEY);
        INSERT INTO @Sessions (id)
        SELECT id
        FROM dbo.chatsession
        WHERE empresa_id = @EmpresaId
          AND (
                user_id = @UserId
             OR LOWER(ISNULL(canal_id, '')) = @contactoLower
             OR REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(ISNULL(canal_id, ''), '+', ''), ' ', ''), '-', ''), '(', ''), ')', '') = @telDigits
          );

        DELETE cm
        FROM dbo.chatmessage AS cm
        INNER JOIN @Sessions AS s ON s.id = cm.session_id;

        DELETE FROM dbo.sesiones
        WHERE session_id IN (SELECT id FROM @Sessions);

        DELETE FROM dbo.chatsession
        WHERE id IN (SELECT id FROM @Sessions);

        -- Canales del usuario en esa empresa
        DELETE FROM dbo.usuarios_canal
        WHERE user_id = @UserId
          AND empresa_id = @EmpresaId;

        -- Limpia la cuenta principal (direcciones/cuotas) y la sincroniza con datos del usuario
        IF @CuentaKeep IS NOT NULL
        BEGIN
            DELETE FROM dbo.direccion WHERE cuenta_id = @CuentaKeep;
            SET @DeletedDirKeep = @DeletedDirKeep + @@ROWCOUNT;

            DELETE cl
            FROM dbo.cuotas_comunidad_lineas AS cl
            INNER JOIN dbo.cuotas_comunidad AS cc ON cc.id = cl.cuota_id
            WHERE cc.cuenta_id = @CuentaKeep;

            DELETE FROM dbo.cuotas_comunidad WHERE cuenta_id = @CuentaKeep;

            UPDATE c
            SET
                c.nombre          = u.nombre,
                c.apellido_1      = u.apellido_1,
                c.apellido_2      = u.apellido_2,
                c.email           = u.email,
                c.telefono        = u.telefono_contacto
            FROM dbo.cuenta AS c
            CROSS APPLY (SELECT nombre, apellido_1, apellido_2, email, telefono_contacto FROM dbo.[user] WHERE id = @UserId) AS u
            WHERE c.id = @CuentaKeep;
        END;

        COMMIT TRAN;

        SELECT
            EmpresaId        = @EmpresaId,
            UserId           = @UserId,
            CuentaConservada = @CuentaKeep,
            CuentasEliminadas= (SELECT COUNT(*) FROM @CuentasDel),
            SessionsEliminadas = (SELECT COUNT(*) FROM @Sessions),
            OrdenesEliminadas  = (SELECT COUNT(*) FROM @Ordenes),
            DireccionesEliminadas = @DeletedDir,
            DireccionesEliminadasCuentaPrincipal = @DeletedDirKeep;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0 ROLLBACK TRAN;
        THROW;
    END CATCH
END;
GO
