# app/schemas/opcion_servicio.py
from typing import Optional
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field

class OpcionServicioBase(BaseModel):
    descripcion: str
    regla_precio: Optional[str] = None
    repetir_cada: int | None = Field(default=None, ge=1, description="Frecuencia en días")
    activo: Optional[bool] = True
    orden: int = 0


class OpcionServicioCreate(OpcionServicioBase):
    servicio_id: UUID

class OpcionServicioUpdate(OpcionServicioBase):
    repetir_cada: int | None = Field(default=None, ge=1, description="Frecuencia en días")

class OpcionServicioRead(OpcionServicioBase):
    id: UUID
    servicio_id: UUID
    model_config = ConfigDict(from_attributes=True)
