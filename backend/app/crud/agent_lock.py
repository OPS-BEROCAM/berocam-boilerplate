from __future__ import annotations

import uuid

from sqlalchemy import text
from sqlalchemy.engine import Connection
from sqlalchemy.exc import SQLAlchemyError


class AgentLockCRUD:
    """Operaciones SYNC para dbo.agent_lock usando Connection."""

    def __init__(self, conn: Connection) -> None:
        self.conn = conn

    def try_acquire(
        self,
        empresa_id: uuid.UUID,
        session_id: str,
        owner_id: uuid.UUID,
        ttl_seconds: int,
    ) -> bool:
        """Intenta adquirir lock por update expirado o insert."""
        update_stmt = text(
            """
            UPDATE dbo.agent_lock
               SET owner_id = :owner_id,
                   locked_until_utc = DATEADD(second, :ttl_seconds, SYSUTCDATETIME()),
                   updated_at_utc = SYSUTCDATETIME()
             WHERE empresa_id = :empresa_id
               AND session_id = :session_id
               AND locked_until_utc < SYSUTCDATETIME()
            """
        )
        updated = self.conn.execute(
            update_stmt,
            {
                "empresa_id": str(empresa_id),
                "session_id": session_id,
                "owner_id": str(owner_id),
                "ttl_seconds": int(ttl_seconds),
            },
        )
        if int(updated.rowcount or 0) > 0:
            return True

        insert_stmt = text(
            """
            INSERT INTO dbo.agent_lock (
                empresa_id, session_id, owner_id, locked_until_utc, updated_at_utc
            )
            VALUES (
                :empresa_id, :session_id, :owner_id,
                DATEADD(second, :ttl_seconds, SYSUTCDATETIME()),
                SYSUTCDATETIME()
            )
            """
        )
        try:
            self.conn.execute(
                insert_stmt,
                {
                    "empresa_id": str(empresa_id),
                    "session_id": session_id,
                    "owner_id": str(owner_id),
                    "ttl_seconds": int(ttl_seconds),
                },
            )
            return True
        except SQLAlchemyError:
            return False

    def renew(
        self,
        empresa_id: uuid.UUID,
        session_id: str,
        owner_id: uuid.UUID,
        ttl_seconds: int,
    ) -> bool:
        """Renueva el lock si aún pertenece al owner y no expiró."""
        stmt = text(
            """
            UPDATE dbo.agent_lock
               SET locked_until_utc = DATEADD(second, :ttl_seconds, SYSUTCDATETIME()),
                   updated_at_utc = SYSUTCDATETIME()
             WHERE empresa_id = :empresa_id
               AND session_id = :session_id
               AND owner_id = :owner_id
               AND locked_until_utc >= SYSUTCDATETIME()
            """
        )
        result = self.conn.execute(
            stmt,
            {
                "empresa_id": str(empresa_id),
                "session_id": session_id,
                "owner_id": str(owner_id),
                "ttl_seconds": int(ttl_seconds),
            },
        )
        return int(result.rowcount or 0) > 0

    def release(
        self,
        empresa_id: uuid.UUID,
        session_id: str,
        owner_id: uuid.UUID,
    ) -> int:
        """Libera el lock solo si coincide owner."""
        stmt = text(
            """
            DELETE FROM dbo.agent_lock
             WHERE empresa_id = :empresa_id
               AND session_id = :session_id
               AND owner_id = :owner_id
            """
        )
        result = self.conn.execute(
            stmt,
            {
                "empresa_id": str(empresa_id),
                "session_id": session_id,
                "owner_id": str(owner_id),
            },
        )
        return int(result.rowcount or 0)
