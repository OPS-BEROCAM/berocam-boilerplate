from __future__ import annotations

import uuid
import json
from typing import Any, Optional

from sqlalchemy import func, insert, select, update
from sqlalchemy.engine import Connection
from sqlalchemy.exc import IntegrityError

from app.models.agemt_job import AgentJob


class AgentJobCRUD:
    """Operaciones SYNC para dbo.agent_job usando Connection."""

    def __init__(self, conn: Connection) -> None:
        self.conn = conn

    @staticmethod
    def _is_duplicate_error(exc: IntegrityError) -> bool:
        msg = str(getattr(exc, "orig", exc)).lower()
        return "2627" in msg or "2601" in msg or "duplicate key" in msg

    def create_queued(
        self,
        job_id: uuid.UUID,
        empresa_id: uuid.UUID,
        dominio: str,
        session_id: str,
        canal: Optional[str] = None,
        request_json: Optional[dict[str, Any] | str] = None,
        trace_id: Optional[str] = None,
        correlation_id: Optional[str] = None,
    ) -> None:
        """Inserta un job en estado queued de forma idempotente por PK."""
        if isinstance(request_json, str):
            request_text = request_json
        elif isinstance(request_json, dict):
            request_text = json.dumps(request_json, ensure_ascii=False)
        else:
            request_text = "{}"

        stmt = insert(AgentJob).values(
            job_id=job_id,
            empresa_id=empresa_id,
            dominio=dominio,
            canal=canal,
            session_id=session_id,
            request_json=request_text,
            status="queued",
            attempt=0,
            error_text=None,
            created_at_utc=func.sysutcdatetime(),
            started_at_utc=None,
            finished_at_utc=None,
            trace_id=trace_id,
            correlation_id=correlation_id,
        )
        try:
            self.conn.execute(stmt)
        except IntegrityError as exc:
            if self._is_duplicate_error(exc):
                return
            raise

    def mark_processing(self, job_id: uuid.UUID) -> int:
        """Marca el job como processing e incrementa attempt."""
        stmt = (
            update(AgentJob)
            .where(AgentJob.job_id == job_id)
            .where(AgentJob.status.in_(("queued", "processing")))
            .values(
                status="processing",
                started_at_utc=func.coalesce(AgentJob.started_at_utc, func.sysutcdatetime()),
                attempt=AgentJob.attempt + 1,
            )
        )
        result = self.conn.execute(stmt)
        return int(result.rowcount or 0)

    def mark_done(self, job_id: uuid.UUID, result: dict[str, Any] | None = None) -> int:
        """Marca el job como done (sin persistir payload de resultado)."""
        stmt = (
            update(AgentJob)
            .where(AgentJob.job_id == job_id)
            .where(AgentJob.status != "canceled")
            .values(
                status="done",
                finished_at_utc=func.sysutcdatetime(),
                error_text=None,
            )
        )
        db_result = self.conn.execute(stmt)
        return int(db_result.rowcount or 0)

    def mark_failed(self, job_id: uuid.UUID, error_text: str) -> int:
        """Marca el job como failed y guarda el texto de error."""
        stmt = (
            update(AgentJob)
            .where(AgentJob.job_id == job_id)
            .where(AgentJob.status != "canceled")
            .values(
                status="failed",
                finished_at_utc=func.sysutcdatetime(),
                error_text=error_text,
            )
        )
        result = self.conn.execute(stmt)
        return int(result.rowcount or 0)

    def mark_canceled(self, job_id: uuid.UUID) -> int:
        """Cancela un job solo cuando está queued."""
        stmt = (
            update(AgentJob)
            .where(AgentJob.job_id == job_id)
            .where(AgentJob.status == "queued")
            .values(
                status="canceled",
                finished_at_utc=func.sysutcdatetime(),
            )
        )
        result = self.conn.execute(stmt)
        return int(result.rowcount or 0)

    def get_job_row(self, job_id: uuid.UUID) -> dict[str, Any] | None:
        """Obtiene estado del job para polling."""
        stmt = (
            select(
                AgentJob.job_id,
                AgentJob.status,
                AgentJob.created_at_utc,
                AgentJob.started_at_utc,
                AgentJob.finished_at_utc,
                AgentJob.error_text,
            )
            .where(AgentJob.job_id == job_id)
        )
        row = self.conn.execute(stmt).mappings().first()
        if not row:
            return None

        return {
            "job_id": row["job_id"],
            "status": row["status"],
            "created_at_utc": row["created_at_utc"],
            "started_at_utc": row["started_at_utc"],
            "finished_at_utc": row["finished_at_utc"],
            "error_text": row["error_text"],
        }
