# app/schemas/edificio.py
from pydantic import BaseModel, ConfigDict
from typing import Optional
from uuid import UUID


class EdificioBase(BaseModel):
    nombre: str
    descripcion: Optional[str] = None


class EdificioCreate(EdificioBase):
    pass


class EdificioUpdate(BaseModel):
    nombre: Optional[str] = None
    descripcion: Optional[str] = None


class EdificioRead(EdificioBase):
    id: UUID
    empresa_id: UUID

    model_config = ConfigDict(from_attributes=True)
