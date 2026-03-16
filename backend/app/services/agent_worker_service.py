from __future__ import annotations

import uuid
from typing import Any

from pydantic import BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.crud.agent_job import AgentJobCRUD
from app.crud.agent_lock import AgentLockCRUD
from app.models import ChatMessage
from app.services.agent_executor import procesar_job_batch_sync
from app.utils.logger import logger


class WakeupPayload(BaseModel):
    empresa_id: uuid.UUID
    dominio: str
    session_id: str
    job_id: uuid.UUID
    reason: str = "batch_opened_or_updated"


def _assistant_already_persisted(db: Session, session_id: uuid.UUID, job_id: uuid.UUID) -> bool:
    row = db.execute(
        select(ChatMessage.id)
        .where(
            ChatMessage.session_id == session_id,
            ChatMessage.job_id == job_id,
            ChatMessage.is_user == False,  # SQL Server: evita "IS 0"
        )
        .limit(1)
    ).first()
    return row is not None


def process_wakeup_payload(
    db: Session,
    payload: dict[str, Any],
    *,
    owner_id: uuid.UUID | None = None,
    lock_ttl_seconds: int = 60,
) -> dict[str, Any]:
    """
    Procesa una señal de cola con lock por sesión y control de estado de agent_job.
    No cambia el comportamiento del flujo síncrono actual; solo habilita consumo futuro.
    """
    try:
        msg = WakeupPayload.model_validate(payload)
    except ValidationError as exc:
        logger.warning("Payload de wakeup inválido: %s", exc)
        return {"status": "invalid_payload"}

    try:
        session_uuid = uuid.UUID(str(msg.session_id))
    except Exception:
        logger.warning("session_id inválido en wakeup: %s", msg.session_id)
        return {"status": "invalid_session_id"}

    worker_id = owner_id or uuid.uuid4()
    # Ojo: tras commit/rollback, SQLAlchemy puede invalidar la conexión previa.
    # Recreamos el CRUD (y por tanto Connection) en cada operación.
    def _lock_crud() -> AgentLockCRUD:
        return AgentLockCRUD(db.connection())

    def _job_crud() -> AgentJobCRUD:
        return AgentJobCRUD(db.connection())

    acquired = _lock_crud().try_acquire(
        empresa_id=msg.empresa_id,
        session_id=msg.session_id,
        owner_id=worker_id,
        ttl_seconds=max(int(lock_ttl_seconds), 1),
    )
    if not acquired:
        return {"status": "locked"}

    try:
        # Garantiza fila de job para trazabilidad incluso si el productor falló al persistir.
        _job_crud().create_queued(
            job_id=msg.job_id,
            empresa_id=msg.empresa_id,
            dominio=msg.dominio,
            canal="other",
            session_id=msg.session_id,
            request_json=payload,
        )
        db.commit()

        row = _job_crud().get_job_row(msg.job_id)
        if row and row.get("status") in {"done", "canceled"}:
            return {"status": "already_terminal", "job_status": row.get("status")}

        if _assistant_already_persisted(db, session_uuid, msg.job_id):
            _job_crud().mark_done(msg.job_id)
            db.commit()
            return {"status": "already_done"}

        updated = _job_crud().mark_processing(msg.job_id)
        db.commit()
        if updated <= 0:
            row = _job_crud().get_job_row(msg.job_id)
            return {"status": "not_claimed", "job_status": (row or {}).get("status")}

        bot_msg = procesar_job_batch_sync(
            db,
            empresa_id=msg.empresa_id,
            session_id=session_uuid,
            job_id=msg.job_id,
        )
        _job_crud().mark_done(msg.job_id)
        db.commit()


        if not bot_msg:
            return {"status": "done_no_output"}

        return {"status": "done", "bot_message_id": str(bot_msg.id)}
    except Exception as exc:
        db.rollback()
        logger.exception("Fallo procesando wakeup payload")
        try:
            _job_crud().mark_failed(msg.job_id, str(exc)[:4000])
            db.commit()
        except Exception:
            db.rollback()
            logger.exception("No se pudo marcar agent_job como failed")
        return {"status": "failed", "error": str(exc)}
    finally:
        try:
            _lock_crud().release(msg.empresa_id, msg.session_id, worker_id)
            db.commit()
        except Exception:
            db.rollback()
            logger.exception("No se pudo liberar agent_lock")
