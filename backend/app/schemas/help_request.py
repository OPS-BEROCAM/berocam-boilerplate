from __future__ import annotations
from typing import Optional, Literal
from uuid import UUID
from datetime import datetime
from pydantic import BaseModel, Field

Status = Literal["pending", "in_progress", "closed"]
Kind = Literal["user_request", "bot_issue"]


class HelpRequestBase(BaseModel):
    session_id: UUID
    user_id: Optional[UUID] = None
    summary: str
    kind: Kind


class HelpRequestCreate(HelpRequestBase):
    empresa_id: UUID


class HelpRequestUpdate(BaseModel):
    summary: Optional[str] = None
    kind: Optional[Kind] = None
    status: Optional[Status] = None
    user_id: Optional[UUID] = None
    closed_by_id: Optional[UUID] = None
    closed_at: Optional[datetime] = None


class HelpRequestUpdateStatus(BaseModel):
    status: Status
    closed_by_id: Optional[UUID] = None
    closed_at: Optional[datetime] = None


class HelpRequestClose(BaseModel):
    closed_by_id: Optional[UUID] = None
    closed_at: Optional[datetime] = None


class HelpRequestOut(BaseModel):
    id: UUID
    session_id: UUID
    empresa_id: UUID
    user_id: Optional[UUID] = None
    summary: str
    kind: Kind
    status: Status
    created_at: datetime
    closed_at: Optional[datetime] = None
    closed_by_id: Optional[UUID] = None

    class Config:
        from_attributes = True
