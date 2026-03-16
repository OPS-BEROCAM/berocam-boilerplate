from __future__ import annotations

import inspect
import uuid
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.crud.agent_job import AgentJobCRUD
from app.infra.queue_client import enqueue_job_message
from app.schemas.agent_job import JobEnqueueRequest, JobEnqueueResponse, JobStatusResponse

router = APIRouter(prefix="/v1/agent", tags=["agent"])


def _as_uuid(value: Any) -> uuid.UUID | None:
    if isinstance(value, uuid.UUID):
        return value
    if isinstance(value, str):
        try:
            return uuid.UUID(value)
        except ValueError:
            return None
    return None


def _parse_create_result(result: Any) -> tuple[bool, uuid.UUID | None, str | None]:
    # Compatibilidad futura: algunos CRUD devuelven metadatos de idempotencia.
    if result is None:
        return True, None, None
    if isinstance(result, bool):
        return result, None, None
    if isinstance(result, dict):
        created = bool(result.get("created", True))
        existing_job_id = _as_uuid(result.get("job_id") or result.get("existing_job_id"))
        existing_status = result.get("status") or result.get("existing_status")
        return created, existing_job_id, existing_status
    return True, None, None


@router.post("/jobs", response_model=JobEnqueueResponse, status_code=status.HTTP_202_ACCEPTED)
def enqueue_agent_job(
    body: JobEnqueueRequest,
    db: Session = Depends(get_db),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", max_length=128),
) -> JobEnqueueResponse:
    job_id = uuid.uuid4()
    crud = AgentJobCRUD(db.connection())

    create_kwargs: dict[str, Any] = {
        "job_id": job_id,
        "empresa_id": body.empresa_id,
        "dominio": body.dominio,
        "canal": body.canal,
        "session_id": body.session_id,
        "request_json": body.request,
    }

    supports_idempotency = "idempotency_key" in inspect.signature(crud.create_queued).parameters
    if supports_idempotency and idempotency_key:
        create_kwargs["idempotency_key"] = idempotency_key

    try:
        create_result = crud.create_queued(**create_kwargs)
        created, existing_job_id, existing_status = _parse_create_result(create_result)
        if not created:
            if existing_job_id is None:
                db.rollback()
                raise HTTPException(
                    status_code=500,
                    detail="El CRUD devolvió duplicado sin job_id; no se encola para evitar reenvío",
                )
            db.commit()
            return JobEnqueueResponse(job_id=existing_job_id, status=existing_status or "queued")

        enqueue_job_message(
            {
                "job_id": str(job_id),
                "empresa_id": str(body.empresa_id),
                "dominio": body.dominio,
                "canal": body.canal,
                "session_id": body.session_id,
                "request": body.request,
            }
        )
        db.commit()
        return JobEnqueueResponse(job_id=job_id, status="queued")
    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"No se pudo encolar el job: {exc}")


@router.get("/jobs/{job_id}", response_model=JobStatusResponse)
def get_agent_job_status(
    job_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> JobStatusResponse:
    crud = AgentJobCRUD(db.connection())
    row = crud.get_job_row(job_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Job no encontrado")
    return JobStatusResponse.model_validate(row)


@router.post("/jobs/{job_id}/cancel", response_model=None)
def cancel_agent_job(
    job_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> Any:
    crud = AgentJobCRUD(db.connection())
    row = crud.get_job_row(job_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Job no encontrado")

    updated = crud.mark_canceled(job_id)
    if updated > 0:
        db.commit()
        return {"job_id": str(job_id), "status": "canceled"}

    latest = crud.get_job_row(job_id)
    status_actual = latest["status"] if latest else row["status"]
    return JSONResponse(
        status_code=status.HTTP_409_CONFLICT,
        content={
            "job_id": str(job_id),
            "status_actual": status_actual,
            "reason": "job_already_started_or_terminal",
        },
    )
