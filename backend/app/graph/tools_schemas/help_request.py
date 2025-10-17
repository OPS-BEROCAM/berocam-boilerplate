# app/graph/tools_schemas.py  (añadir)
from __future__ import annotations
from typing import Optional, Literal,Any
from uuid import UUID
from pydantic import BaseModel, Field

class RequestHelpArgs(BaseModel):
    summary: str = Field(..., description="Resumen claro y breve de la situación")
    kind: Literal["user_request", "bot_issue"] = Field(..., description="Motivo de la solicitud")
    refs: Optional[dict[str, Any]] = Field(default=None, exclude=True)
