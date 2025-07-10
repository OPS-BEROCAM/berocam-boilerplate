import uuid
from typing import Optional

from datetime import datetime
from pydantic import EmailStr, BaseModel, Field


# Shared properties
class ItemBase(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=1024)
    status: str | None = Field(default=None, max_length=255)
    comments: str | None = Field(default=None, max_length=255)
    created_at : datetime


# Properties to receive on item creation
class ItemCreate(ItemBase):
    pass


class ItemUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    status: Optional[str] = None
    comments: Optional[str] = None
 


 
# Properties to return via API, id is always required
class ItemPublic(ItemBase):
    id: uuid.UUID
    owner_id: uuid.UUID


class ItemsPublic(BaseModel):
    data: list[ItemPublic]
    count: int

