from pydantic import BaseModel, ConfigDict
from typing import Optional
from uuid import UUID

# Base común para creación y lectura
class DetalleOrdenServicioBase(BaseModel):
    orden_id: UUID
    servicio_id: UUID
    descripcion: Optional[str] = None
    cantidad: int = 1
    precio_unitario: float = 0.0
    total: float = 0.0

# Para creación de registros
class DetalleOrdenServicioCreate(DetalleOrdenServicioBase):
    pass

# Para actualizaciones parciales
class DetalleOrdenServicioUpdate(BaseModel):
    servicio_id: Optional[UUID] = None
    descripcion: Optional[str] = None
    cantidad: Optional[int] = None
    precio_unitario: Optional[float] = None
    total: Optional[float] = None

# Para respuesta en lectura
class DetalleOrdenServicioRead(DetalleOrdenServicioBase):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    empresa_id: UUID