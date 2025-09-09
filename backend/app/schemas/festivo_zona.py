# app/schemas/festivo_zona.py
from pydantic import BaseModel
from uuid import UUID
from datetime import date
from typing import Optional

class FestivoZonaBase(BaseModel):
    zona_id: Optional[UUID] = None
    fecha: Optional[date] = None
    recurrente: bool = False
    dia: Optional[int] = None
    mes: Optional[int] = None
    descripcion: Optional[str] = None
    activo: bool = True

class FestivoZonaCreate(FestivoZonaBase): ...
class FestivoZonaUpdate(FestivoZonaBase): ...

class FestivoZonaRead(FestivoZonaBase):
    id: UUID
    class Config:
        from_attributes = True
