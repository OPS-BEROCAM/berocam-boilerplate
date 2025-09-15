from typing import Optional
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field
from datetime import date


class ServicioBase(BaseModel):
    nombre: str
    descripcion: Optional[str] = None
    restricciones_cobertura: Optional[str] = None
    condiciones_especiales: Optional[str] = None
    fecha_inicio: Optional[date] = None
    fecha_fin: Optional[date] = None
    activo: Optional[bool] = True
    repetir_cada: int | None = Field(default=None, ge=1, description="Frecuencia en días")

class ServicioCreate(ServicioBase):
    pass

class ServicioUpdate(ServicioBase):
    repetir_cada: int | None = Field(default=None, ge=1, description="Frecuencia en días")

class ServicioOut(ServicioBase):
    id: UUID
    empresa_id: UUID

    model_config = ConfigDict(
        from_attributes=True
    )