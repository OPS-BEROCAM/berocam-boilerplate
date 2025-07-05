from typing import Optional
from uuid import UUID
from pydantic import BaseModel

class ServicioBase(BaseModel):
    nombre: str
    descripcion: Optional[str] = None
    regla_precio: Optional[str] = None
    opciones_disponibles: Optional[str] = None
    restricciones_cobertura: Optional[str] = None
    condiciones_especiales: Optional[str] = None
    activo: Optional[bool] = True

class ServicioCreate(ServicioBase):
    pass

class ServicioUpdate(ServicioBase):
    pass

class ServicioOut(ServicioBase):
    id: UUID
    empresa_id: UUID

    class Config:
        from_attributes = True
