import uuid
from pydantic import BaseModel, EmailStr, Field

class RoleRead(BaseModel):
    id: uuid.UUID
    name: str

    class Config:
        from_attributes = True

    