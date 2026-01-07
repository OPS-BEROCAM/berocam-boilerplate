from pydantic import BaseModel, ConfigDict
from uuid import UUID
from datetime import date, time, datetime
from typing import Optional

class ScheduledEventBase(BaseModel):
    run_date: date
    run_time: Optional[time] = None
    event_type: str
    user_id: UUID
    payload: Optional[str] = None

class ScheduledEventCreate(ScheduledEventBase):
    pass

class ScheduledEventUpdate(BaseModel):
    sent: Optional[bool] = None

class ScheduledEventRead(ScheduledEventBase):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    empresa_id: UUID
    run_dt_utc: datetime
    sent: bool
    sent_at: Optional[datetime]
    user_action: Optional[str]
    action_at: Optional[datetime]
    action_channel: Optional[str]
