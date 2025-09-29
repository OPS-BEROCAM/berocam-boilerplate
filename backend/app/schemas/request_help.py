# app/tools/request_help.py
from pydantic import BaseModel, Field
from typing import Literal, Optional
from uuid import UUID

HelpType = Literal["user_request", "bot_issue"]

class RequestHelpInput(BaseModel):
    session_id: UUID = Field(..., description="ID de la sesión de chat")
    user_id: Optional[UUID] = Field(None, description="ID del usuario (si se conoce)")
    summary: str = Field(..., description="Resumen breve y claro de la situación")
    kind: HelpType = Field(..., description="user_request | bot_issue")

class RequestHelpResult(BaseModel):
    help_request_id: UUID
    status: Literal["created", "error"]
    message: str