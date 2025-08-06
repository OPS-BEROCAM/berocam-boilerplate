from pydantic import BaseModel, ConfigDict
from uuid import UUID
from datetime import date, time
from enum import Enum


class EstadoValidacion(str, Enum):
    valido = "valido"
    advertencia = "advertencia"
    conflicto = "conflicto"


class EstadoConfirmacion(str, Enum):
    pendiente = "pendiente"
    confirmado = "confirmado"
    realizado = "realizado"


class ServicioAsignadoBase(BaseModel):
    empresa_id: UUID
    zona_id: UUID
    tipo_servicio_id: UUID
    fecha: date
    hora_inicio: time
    duracion_total: int
    estado_validacion: EstadoValidacion
    estado_confirmacion: EstadoConfirmacion


class ServicioAsignadoCreate(ServicioAsignadoBase):
    pass


class ServicioAsignadoUpdate(ServicioAsignadoBase):
    pass


class ServicioAsignadoRead(ServicioAsignadoBase):
    id: UUID

    model_config = ConfigDict(from_attributes=True)

