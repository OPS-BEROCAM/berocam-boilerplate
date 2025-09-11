from pydantic import BaseModel, Field
from uuid import UUID
from datetime import date, time
from typing import Optional

class SolicitudDisponibilidad(BaseModel):
    zona_id: UUID
    fecha: date
    tipo_servicio_id: UUID | None = None
    opcion_servicio_id: Optional[UUID] = None
    duracion_minutos: int | None = Field(default=None, ge=1)
    # Contexto opcional
    orden_id: UUID | None = None              # reagendar / reglas cliente
    prefer_hora: time | None = None           # para “mejor alternativa”
    ignore_asignacion_id: UUID | None = None  # no contar su propia reserva

class Slot(BaseModel):
    hora_inicio: time
    hora_fin: time
    capacidad_cumplida: bool = True
    motivos: list[str] = []

class DisponibilidadResponse(BaseModel):
    fecha: date
    zona_id: UUID
    slots: list[Slot]
    mejor_alternativa: Slot | None = None
    avisos_dia: list[str] = []
