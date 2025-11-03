from pydantic import BaseModel, ConfigDict
from uuid import UUID
from datetime import date, time
from enum import Enum
from typing import Optional


class EstadoValidacion(str, Enum):
    valido = "valido"
    advertencia = "advertencia"
    conflicto = "conflicto"


class EstadoConfirmacion(str, Enum):
    pendiente = "pendiente"
    confirmado = "confirmado"
    realizado = "realizado"


class ServicioAsignadoBase(BaseModel):
    zona_id: UUID
    tipo_servicio_id: UUID
    opcion_servicio_id: Optional[UUID] = None
    fecha: date
    hora_inicio: time
    duracion_total: int
    estado_validacion: EstadoValidacion
    estado_confirmacion: EstadoConfirmacion
    orden_id: Optional[UUID] = None


class ServicioAsignadoCreate(ServicioAsignadoBase):
    pass

class ServicioAsignadoUpdate(ServicioAsignadoBase):
    orden_id: Optional[UUID] = None

class ServicioAsignadoEstadoConfirmacionUpdate(BaseModel):
    estado_confirmacion: EstadoConfirmacion

class ServicioAsignadoRead(ServicioAsignadoBase):
    id: UUID
    empresa_id: UUID
    orden_codigo: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)

