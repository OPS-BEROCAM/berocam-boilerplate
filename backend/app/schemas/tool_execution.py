# app/schemas/tool_execution.py
from __future__ import annotations
from typing import Any, Optional, Literal
from uuid import UUID
from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict

ToolStatus = Literal["running", "ok", "error"]


class ToolExecutionBase(BaseModel):
    """
    Base común. En DB guardamos `result_json` (TEXT);
    en la API/esquema exponemos `result` (Any) para que sea cómodo.
    """
    session_id: UUID
    tool_call_id: str = Field(..., min_length=1)
    tool_name: str = Field(..., min_length=1)
    status: ToolStatus = "running"
    result: Optional[Any] = None
    fingerprint: Optional[str] = None  # Para dedupe semántico
    user_id: Optional[UUID] = None  # Para dedupe por usuario


class ToolExecutionCreate(ToolExecutionBase):
    """
    Para crear/reservar una ejecución (idempotencia).
    Normalmente status='running' y result=None.
    """
    pass


class ToolExecutionFinish(BaseModel):
    """
    Para finalizar una ejecución con su resultado.
    """
    status: Literal["ok", "error"] = "ok"
    result: Any = Field(default_factory=dict)


class ToolExecutionRead(ToolExecutionBase):
    """
    Para devolver al exterior (API / debug).
    """
    id: int
    created_at: datetime
    updated_at: datetime

    # Permite construir desde ORM (SQLAlchemy)
    model_config = ConfigDict(from_attributes=True)
