from typing import Optional
from enum import Enum
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field
from datetime import date


class TipoFacturacion(str, Enum):
    PUNTUAL = "puntual"
    MENSUAL = "mensual"


class ServicioBase(BaseModel):
    nombre: str
    descripcion: Optional[str] = None
    restricciones_cobertura: Optional[str] = None
    condiciones_especiales: Optional[str] = None
    tipo_facturacion: Optional[TipoFacturacion] = Field(default=TipoFacturacion.PUNTUAL)
    post_pricing_formula: Optional[dict] = None
    pricing_inconsistencias: Optional[dict] = None
    fecha_inicio: Optional[date] = None
    fecha_fin: Optional[date] = None
    activo: Optional[bool] = True
    orden: int = 0

class ServicioCreate(ServicioBase):
    pass

class ServicioUpdate(ServicioBase):
    pass
class ServicioOut(ServicioBase):
    id: UUID
    empresa_id: UUID

    model_config = ConfigDict(
        from_attributes=True
    )
