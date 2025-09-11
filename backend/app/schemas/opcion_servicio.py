# app/schemas/opcion_servicio.py
from typing import Optional
from uuid import UUID
from pydantic import BaseModel, ConfigDict

class OpcionServicioBase(BaseModel):
    descripcion: str
    regla_precio: Optional[str] = None
    activo: Optional[bool] = True

class OpcionServicioCreate(OpcionServicioBase):
    servicio_id: UUID

class OpcionServicioUpdate(OpcionServicioBase):
    pass

class OpcionServicioRead(OpcionServicioBase):
    id: UUID
    servicio_id: UUID
    model_config = ConfigDict(from_attributes=True)
