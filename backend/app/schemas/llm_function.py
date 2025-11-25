from datetime import datetime
from typing import Optional
from uuid import UUID
from pydantic import BaseModel, Field, field_validator


class LlmFunctionBase(BaseModel):
    code: str = Field(
        ...,
        max_length=100,
        description="Código único definido por el usuario (ej. 'calendar', 'orders')",
    )
    name: str = Field(..., max_length=150)
    description: Optional[str] = Field(None, max_length=400)
    category: Optional[str] = Field(None, max_length=50)
    is_active: bool = True

    @field_validator("code")
    @classmethod
    def normalize_code(cls, v: str) -> str:
        # Normalizamos el código: trim, minúsculas
        v = v.strip()
        if not v:
            raise ValueError("El código de función no puede estar vacío")
        return v.lower()


class LlmFunctionCreate(LlmFunctionBase):
    pass


class LlmFunctionUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    category: Optional[str] = None
    is_active: Optional[bool] = None


class LlmFunctionOut(LlmFunctionBase):
    id: UUID
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
