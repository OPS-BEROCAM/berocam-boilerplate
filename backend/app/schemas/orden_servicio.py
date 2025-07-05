from pydantic import BaseModel, ConfigDict
from uuid import UUID
from datetime import datetime
from typing import Optional, List

class OrdenServicioBase(BaseModel):
    cliente_id: UUID
    direccion_id: UUID
    observaciones: Optional[str] = None

class OrdenServicioCreate(OrdenServicioBase):
    pass  # empresa y user se inyectan desde contexto

class OrdenServicioRead(OrdenServicioBase):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    empresa_id: UUID
    fecha_creacion: datetime
    estado: str

class OrdenServicioUpdate(BaseModel):
    # Solo los campos que pueden modificarse
    cliente_id: Optional[UUID] = None
    direccion_id: Optional[UUID] = None
    observaciones: Optional[str] = None
    estado: Optional[str] = None  # Por ejemplo: "aceptada", "cancelada", etc.