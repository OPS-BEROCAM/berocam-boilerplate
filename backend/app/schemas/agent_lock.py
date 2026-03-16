from __future__ import annotations

import uuid
from typing import Any, Literal

from pydantic import BaseModel


class QueueMessage(BaseModel):
    """Mensaje transportado por la cola (worker input)."""

    job_id: uuid.UUID
    empresa_id: uuid.UUID
    dominio: str
    canal: Literal["web", "whatsapp", "email", "other"]
    session_id: str
    request: dict[str, Any]
