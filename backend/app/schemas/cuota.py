# app/schemas/cuota.py
from __future__ import annotations

from datetime import date, datetime
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, Field, AliasChoices, ConfigDict

from app.models.cuota import EstadoCuota, TipoPagoCuota


# ========= LÍNEAS / CONCEPTOS DE CUOTA =========

class CuotaLineaBase(BaseModel):
    concepto: str
    descripcion: Optional[str] = None
    importe: float = 0.0


class CuotaLineaCreate(CuotaLineaBase):
    """
    Datos para crear/actualizar una línea de cuota.
    No lleva id ni orden, eso lo gestiona el backend.
    """
    pass


class CuotaLineaRead(CuotaLineaBase):
    id: UUID
    orden: int

    class Config:
        from_attributes = True


# ========= CUOTA PRINCIPAL =========

class CuotaBase(BaseModel):
    """
    Campos comunes de una cuota de comunidad.
    """
    direccion_id: UUID
    cuenta_id: UUID = Field(...)

    anio: int
    mes: int  # 1..12

    fecha_vencimiento: Optional[date] = None

    estado_pago: EstadoCuota = EstadoCuota.pendiente
    tipo_pago: TipoPagoCuota = TipoPagoCuota.sin_definir

    notas: Optional[str] = None


class CuotaCreate(CuotaBase):
    """
    Crear una cuota de comunidad con sus líneas.
    El importe_total se calculará en el backend como suma de las líneas.
    """
    lineas: List[CuotaLineaCreate]


class CuotaUpdate(BaseModel):
    """
    Actualización parcial de una cuota:
    - cambiar estado de pago, tipo de pago, fecha de pago, notas
    - opcionalmente, reemplazar las líneas
    """
    direccion_id: Optional[UUID] = None
    cuenta_id: Optional[UUID] = None

    anio: Optional[int] = None
    mes: Optional[int] = None

    fecha_vencimiento: Optional[date] = None

    estado_pago: Optional[EstadoCuota] = None
    tipo_pago: Optional[TipoPagoCuota] = None
    fecha_pago: Optional[date] = None

    notas: Optional[str] = None

    # si se envía, el backend puede decidir si sustituye todas las líneas por estas
    lineas: Optional[List[CuotaLineaCreate]] = None

    model_config = ConfigDict(populate_by_name=True)


class CuotaRead(CuotaBase):
    """
    Representación completa de la cuota que se devuelve al front.
    Incluye campos derivados (labels de dirección y propietario).
    """
    id: UUID
    empresa_id: UUID

    importe_total: float
    fecha_pago: Optional[date] = None

    created_at: datetime
    updated_at: datetime

    # campos “derivados” que rellenaremos en la API para facilitar el front
    direccion_label: Optional[str] = None

    propietario_nombre: Optional[str] = None
    propietario_email: Optional[str] = None
    propietario_telefono: Optional[str] = None

    lineas: List[CuotaLineaRead] = []

    model_config = ConfigDict(from_attributes=True)
