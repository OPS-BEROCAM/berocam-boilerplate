import uuid
from pydantic import BaseModel, EmailStr, Field,ConfigDict

class RoleRead(BaseModel):
    id: uuid.UUID
    name: str

    model_config = ConfigDict(
        from_attributes=True
    )

    