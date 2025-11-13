# app/schemas/acceso.py
from pydantic import BaseModel, ConfigDict, EmailStr
from uuid import UUID
from datetime import datetime
from typing import Optional
from enum import Enum


class EstadoAcceso(str, Enum):
    pendiente = "pendiente"
    activo = "activo"
    consumido = "consumido"
    cancelado = "cancelado"
    expirado = "expirado"


class AccesoBase(BaseModel):
    edificio_id: UUID
    direccion_id: Optional[UUID] = None

    nombre_completo: str
    email: Optional[EmailStr] = None
    telefono: Optional[str] = None
    numero_documento: Optional[str] = None

    enviar_autorizado: bool = False
    matricula_vehiculo: Optional[str] = None
    num_acompanantes: int = 0

    fecha_hora_entrada: datetime
    fecha_hora_salida: datetime
    margen_entrada: int = 0
    margen_salida: int = 0


class AccesoCreate(AccesoBase):
    pass


class AccesoUpdate(BaseModel):
    edificio_id: Optional[UUID] = None
    direccion_id: Optional[UUID] = None
    nombre_completo: Optional[str] = None
    email: Optional[EmailStr] = None
    telefono: Optional[str] = None
    numero_documento: Optional[str] = None
    enviar_autorizado: Optional[bool] = None
    matricula_vehiculo: Optional[str] = None
    num_acompanantes: Optional[int] = None
    fecha_hora_entrada: Optional[datetime] = None
    fecha_hora_salida: Optional[datetime] = None
    margen_entrada: Optional[int] = None
    margen_salida: Optional[int] = None
    estado: Optional[EstadoAcceso] = None
    managed_by: Optional[UUID] = None


class AccesoRead(AccesoBase):
    id: UUID
    empresa_id: UUID
    created_at: datetime
    modified_at: datetime
    estado: EstadoAcceso
    created_by_id: Optional[UUID] = None
    managed_by_id: Optional[UUID] = None

    # para mostrar QR directamente en front
    qr_value: Optional[str] = None
    qr_url_operador: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)
