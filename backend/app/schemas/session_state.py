# app/schemas/session_state.py
from __future__ import annotations

from typing import Any, Dict, Optional
from uuid import UUID
from pydantic import BaseModel, Field


JSONState = Dict[str, Any]  # Estado libre que entiende LangGraph


class SessionStateBase(BaseModel):
    """Metadatos opcionales, útiles para filtrar o depurar."""
    empresa_id: Optional[UUID] = None
    user_id: Optional[UUID] = None
    canal: Optional[str] = None
    lang: Optional[str] = "es"


class SessionStateCreate(SessionStateBase):
    """
    Datos para crear/actualizar (upsert) el snapshot de una sesión.
    - `state`: dict del estado (se serializa a JSON).
    """
    session_id: UUID
    state: JSONState = Field(default_factory=dict)


class SessionStateUpdate(BaseModel):
    """
    Actualización del snapshot completo (reemplazo).
    Si quieres “patch" por campos, hazlo en tu capa de estado y pasa aquí el resultado final.
    """
    state: JSONState


class SessionStateOut(SessionStateBase):
    """Modelo de salida si expones esta entidad por API."""
    session_id: UUID
    state: JSONState
    # Opcional: añade created_at / updated_at si lo vas a mostrar por API.
