from __future__ import annotations
from typing import Optional, Literal
from uuid import UUID
from datetime import datetime
from pydantic import BaseModel, ConfigDict 

Status = Literal["pending", "in_progress", "closed"]
Kind = Literal["user_request", "bot_issue", "notification"]


class HelpRequestBase(BaseModel):
    session_id: Optional[UUID] = None
    user_id: Optional[UUID] = None
    summary: str
    kind: Kind


class HelpRequestCreate(HelpRequestBase):
    empresa_id: UUID


class HelpRequestUpdate(BaseModel):
    summary: Optional[str] = None
    comments: Optional[str] = None
    kind: Optional[Kind] = None
    status: Optional[Status] = None
    user_id: Optional[UUID] = None
    updated_by_id: Optional[UUID] = None
    last_updated_at: Optional[datetime] = None


class HelpRequestUpdateStatus(BaseModel):
    status: Status
    updated_by_id: Optional[UUID] = None
    last_updated_at: Optional[datetime] = None


class HelpRequestClose(BaseModel):
    updated_by_id: Optional[UUID] = None
    last_updated_at: Optional[datetime] = None


class HelpRequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)  # <- sustituye a orm_mode

    id: UUID
    session_id: UUID
    empresa_id: UUID
    user_id: Optional[UUID] = None
    summary: str
    comments: Optional[str] = None
    kind: Kind
    status: Status
    created_at: datetime
    last_updatet_at: Optional[datetime] = None
    updated_by_id: Optional[UUID] = None

# Properties to return via API, id is always required

class HelpRequestsOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    data: list[HelpRequestOut]
    count: int

 
