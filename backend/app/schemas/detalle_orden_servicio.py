from pydantic import BaseModel, ConfigDict
from typing import Optional
from uuid import UUID

from app.schemas.opcion_servicio import OpcionServicioRead

# Base común
class DetalleOrdenServicioBase(BaseModel):
    servicio_id: UUID
    descripcion: Optional[str] = None
    cantidad: int = 1

# Para creación (no recibe orden_id ni empresa_id)
class DetalleOrdenServicioCreate(DetalleOrdenServicioBase):
    orden_id: UUID | None = None 
    precio_unitario: Optional[float] = 0.0
    total: Optional[float] = 0.0
    
    opcion_servicio_id: Optional[UUID] = None
 

# Para actualizaciones parciales
class DetalleOrdenServicioUpdate(BaseModel):
    descripcion: Optional[str] = None
    cantidad: Optional[int] = None
    precio_unitario: Optional[float] = None
    total: Optional[float] = None
    
    opcion_servicio_id: Optional[UUID] = None

# Para respuesta en lectura
class DetalleOrdenServicioRead(DetalleOrdenServicioBase):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    orden_id: UUID
    empresa_id: UUID
    precio_unitario: float
    total: float
    
    opcion_servicio_id: Optional[UUID] = None
    opcion_servicio: Optional[OpcionServicioRead] = None
