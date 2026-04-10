# app/schemas/orden_servicio.py

from pydantic import BaseModel, ConfigDict, Field, AliasChoices, field_validator
from uuid import UUID
from datetime import datetime, date, time
from typing import Optional, List
from enum import Enum

from app.schemas.detalle_orden_servicio import (
    DetalleOrdenServicioCreate,
    DetalleOrdenServicioRead,
)
from app.schemas.cuenta import CuentaOut as CuentaOut
from app.schemas.direccion import DireccionRead

class EstadoOrden(str, Enum):
    pendiente = "pendiente"
    confirmada = "confirmada"
    reagendada = "reagendada"
    cancelada = "cancelada"
    finalizada = "finalizada"

class MetodoPago(str, Enum):
    efectivo = "efectivo"
    tarjeta = "tarjeta"
    transferencia = "transferencia"


# ---------- Base ----------
class OrdenServicioBase(BaseModel):
    cuenta_id: UUID = Field(...)
    direccion_id: UUID

    observaciones: Optional[str] = Field(
        default=None,
        description=(
            "Indicaciones del usuario para el servicio. "
            "Puede ser una cadena vacía si el usuario no añadió nada."
        ),
    )
    metodo_pago: MetodoPago = Field(
        ...,
        description=(
            "Método de pago elegido por la cuenta/usuario. "
            "Valores válidos: efectivo, tarjeta, transferencia."
        ),
    )
    resumen: Optional[str] = Field(
        default=None,
        description=(
            "Resumen de confirmación que genera el LLM y se lee al usuario antes de crear la orden."
        ),
    )
    cotizacion: Optional[str] = Field(
        default=None,
        description=(
            "Cotización o razonamiento de precios generado por el LLM, explicando cómo se calcula el importe."
        ),
    )

    # Código legible de la orden (ej. NNN--000001)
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
    responsable_recurso_id: Optional[UUID] = None
    fecha_creacion: datetime

    # Relaciones
    cuenta: Optional[CuentaOut] = None
    direccion: Optional[DireccionRead] = None
    detalles: List[DetalleOrdenServicioRead] = []

    @field_validator("metodo_pago", mode="before")
    @classmethod
    def _default_metodo_pago(cls, value):
        # Si viene NULL desde BD, lo consideramos "efectivo" para la respuesta.
        if value is None:
            return MetodoPago.efectivo
        if isinstance(value, str):
            v = value.strip().lower().replace("_", " ")
            if v in {"link de pago", "link pago", "link de pagos", "payment link", "pay link"}:
                return MetodoPago.tarjeta
            if v in {
                "transferencia",
                "transfer",
                "bank transfer",
                "transferencia bancaria",
                "virement",
                "virement bancaire",
            }:
                return MetodoPago.transferencia
            if v in {
                "tarjeta",
                "tarjeta de credito",
                "tarjeta de crédito",
                "credit card",
                "card",
                "carte",
                "carte bancaire",
            }:
                return MetodoPago.tarjeta
            if v in {"efectivo", "cash", "especes", "espèces"}:
                return MetodoPago.efectivo
        return value


# ---------- Update ----------
class OrdenServicioUpdate(BaseModel):
    cuenta_id: Optional[UUID] = None
    direccion_id: Optional[UUID] = None
    observaciones: Optional[str] = None
    metodo_pago: Optional[MetodoPago] = None
    resumen: Optional[str] = None
    cotizacion: Optional[str] = None
    codigo: Optional[str] = None
    estado: Optional[EstadoOrden] = None
    # Permitir reemplazar detalles (entero)
    detalles: Optional[List[DetalleOrdenServicioCreate]] = None

    model_config = ConfigDict(populate_by_name=True)


# ---------- Cambio de estado ----------
class OrdenCambioEstado(BaseModel):
    nuevo_estado: EstadoOrden
    zona_id: Optional[UUID] = None
    fecha: Optional[date] = None
    hora_inicio: Optional[time] = None

# ---------- Enviar QR a operador de campo ----------

class EnviarQROperadorRequest(BaseModel):
    telefono: str


class EnviarQROperadorResponse(BaseModel):
    ok: bool
    detail: str
    to: Optional[str] = None
    qr_url: str
    
# ---------- Asignar recurso responsable ----------
class OrdenAsignarResponsableRequest(BaseModel):
    recurso_id: UUID
    
class OrdenAsignarResponsableResponse(BaseModel):
    ok: bool
    detail: str
    to: str | None = None
    qr_url: str | None = None
