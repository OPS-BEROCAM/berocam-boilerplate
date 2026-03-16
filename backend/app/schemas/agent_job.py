from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


JobStatus = Literal["queued", "processing", "done", "failed", "canceled"]
JobChannel = Literal["web", "whatsapp", "email", "other"]


class JobEnqueueRequest(BaseModel):
    """Payload para crear un trabajo asíncrono."""

    empresa_id: uuid.UUID
    dominio: str = Field(min_length=1, max_length=200)
    canal: JobChannel = "web"
    session_id: str = Field(min_length=1, max_length=128)
    request: dict[str, Any]


class JobEnqueueResponse(BaseModel):
    """Respuesta al crear el job."""

    job_id: uuid.UUID
    status: JobStatus


class JobStatusResponse(BaseModel):
    """Estado actual del job."""

    job_id: uuid.UUID
    status: JobStatus

    created_at_utc: datetime
    started_at_utc: Optional[datetime] = None
    finished_at_utc: Optional[datetime] = None

    error_text: Optional[str] = None
