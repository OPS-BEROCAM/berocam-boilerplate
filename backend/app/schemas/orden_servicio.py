# app/schemas/orden_servicio.py

from pydantic import BaseModel, ConfigDict
from uuid import UUID
from datetime import datetime, date, time
from typing import Optional, List
from enum import Enum

from app.schemas.detalle_orden_servicio import (
    DetalleOrdenServicioCreate,
    DetalleOrdenServicioRead,
)
from app.schemas.cliente import ClienteOut
from app.schemas.direccion_cliente import DireccionClienteRead

class EstadoOrden(str, Enum):
    pendiente = "pendiente"
    confirmada = "confirmada"
    reagendada = "reagendada"
    cancelada = "cancelada"
    finalizada = "finalizada"


# ---------- Base ----------
class OrdenServicioBase(BaseModel):
    cliente_id: UUID
    direccion_id: UUID
    observaciones: Optional[str] = None
    metodo_pago: Optional[str] = None
    resumen: Optional[str] = None
    codigo: Optional[str] = None


# ---------- Crear ----------
class OrdenServicioCreate(OrdenServicioBase):
    fecha: date
    hora_inicio: time
    zona_id: UUID
    detalles: List[DetalleOrdenServicioCreate]


# ---------- Lectura ----------
class OrdenServicioRead(OrdenServicioBase):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    estado: EstadoOrden
    user_id: UUID
    empresa_id: UUID
    fecha_creacion: datetime

    # Relaciones
    cliente: Optional[ClienteOut] = None
    direccion: Optional[DireccionClienteRead] = None
    detalles: List[DetalleOrdenServicioRead] = []


# ---------- Update ----------
class OrdenServicioUpdate(BaseModel):
    cliente_id: Optional[UUID] = None
    direccion_id: Optional[UUID] = None
    observaciones: Optional[str] = None
    metodo_pago: Optional[str] = None
    resumen: Optional[str] = None
    codigo: Optional[str] = None
    estado: Optional[EstadoOrden] = None
    # Permitir reemplazar detalles (entero)
    detalles: Optional[List[DetalleOrdenServicioCreate]] = None


# ---------- Cambio de estado ----------
class OrdenCambioEstado(BaseModel):
    nuevo_estado: EstadoOrden
    zona_id: Optional[UUID] = None
    fecha: Optional[date] = None
    hora_inicio: Optional[time] = None
