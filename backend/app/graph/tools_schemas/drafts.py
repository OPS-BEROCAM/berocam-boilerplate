from __future__ import annotations
from typing import List, Optional, Union
from pydantic import BaseModel, Field, field_validator
from uuid import UUID
from datetime import date, time, datetime

class ClienteDraft(BaseModel):
    nombre: str
    apellido_1: Optional[str] = None
    apellido_2: Optional[str] = None
    email: Optional[str] = None
    telefono: Optional[str] = None
    tipo: Optional[str] = Field(default="persona")

    @field_validator("nombre", mode="before")
    @classmethod
    def strip_nombre(cls, v):
        v = v.strip() if isinstance(v, str) else v
        if not v:
            raise ValueError("nombre es obligatorio")
        return v

class DireccionDraft(BaseModel):
    etiqueta: Optional[str] = None
    calle: Optional[str] = None
    numero_calle: Optional[int] = None
    referencia: Optional[str] = None
    sector: Optional[str] = None
    poblacion: Optional[str] = None
    provincia: Optional[str] = None
    codigo_postal: Optional[str] = None

class DetalleServicioDraft(BaseModel):
    servicio_id: Union[UUID, str] = Field(..., description="UUID del servicio o nombre exacto del catálogo")
    cantidad: int = 1
    descripcion: Optional[str] = None
    precio_unitario: Optional[float] = 0.0
    total: Optional[float] = 0.0

class OrdenDraft(BaseModel):
    observaciones: Optional[str] = None
    servicios: List[DetalleServicioDraft] = Field(default_factory=list)

    # NUEVO: fecha/hora/duración programadas por el usuario
    fecha: Optional[Union[date, str]] = None
    hora_inicio: Optional[Union[time, str]] = None    
    
    @field_validator("servicios")
    @classmethod
    def requiere_servicios(cls, v: List[DetalleServicioDraft]):
        if not v:
            raise ValueError("Debes indicar al menos un servicio")
        return v

    @field_validator("fecha", mode="before")
    @classmethod
    def _coerce_fecha(cls, v):
        if v is None or isinstance(v, ddate):
            return v
        s = str(v).strip()
        for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
            try:
                return datetime.strptime(s, fmt).date()
            except Exception:
                pass
        return v  # deja que pydantic falle si es inválido

    @field_validator("hora_inicio", mode="before")
    @classmethod
    def _coerce_hora(cls, v):
        if v is None or isinstance(v, dtime):
            return v
        s = str(v).strip()
        for fmt in ("%H:%M", "%H:%M:%S"):
            try:
                return datetime.strptime(s, fmt).time().replace(microsecond=0)
            except Exception:
                pass
        return v
