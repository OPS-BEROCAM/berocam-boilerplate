from pydantic import BaseModel, ConfigDict, field_validator
from uuid import UUID
from datetime import time
from typing import Optional


class ZonaGeograficaBase(BaseModel):
    nombre: str
    descripcion: Optional[str] = None
    
    jornada_inicio: time
    jornada_fin: time
    
    sabado_habil: bool = False
    sabado_inicio: Optional[time] = None
    sabado_fin: Optional[time] = None
    
    domingo_habil: bool = False
    domingo_inicio: Optional[time] = None
    domingo_fin: Optional[time] = None
    
    festivo_habil: bool = False
    festivo_inicio: Optional[time] = None
    festivo_fin: Optional[time] = None

 # Validaciones suaves en app (complementan los checks de BD)
    @field_validator("jornada_fin")
    @classmethod
    def _val_lv(cls, v, info):
        ini = info.data.get("jornada_inicio")
        if ini and v and not (ini < v):
            raise ValueError("jornada_inicio debe ser menor que jornada_fin")
        return v

    @field_validator("sabado_fin")
    @classmethod
    def _val_sabado(cls, v, info):
        if info.data.get("sabado_habil"):
            if info.data.get("sabado_inicio") is None or v is None:
                raise ValueError("sabado_inicio y sabado_fin son obligatorios si sabado_habil=True")
            if not (info.data["sabado_inicio"] < v):
                raise ValueError("sabado_inicio debe ser menor que sabado_fin")
        return v

    @field_validator("domingo_fin")
    @classmethod
    def _val_domingo(cls, v, info):
        if info.data.get("domingo_habil"):
            if info.data.get("domingo_inicio") is None or v is None:
                raise ValueError("domingo_inicio y domingo_fin son obligatorios si domingo_habil=True")
            if not (info.data["domingo_inicio"] < v):
                raise ValueError("domingo_inicio debe ser menor que domingo_fin")
        return v

    @field_validator("festivo_fin")
    @classmethod
    def _val_festivo(cls, v, info):
        if info.data.get("festivo_habil"):
            if info.data.get("festivo_inicio") is None or v is None:
                raise ValueError("festivo_inicio y festivo_fin son obligatorios si festivo_habil=True")
            if not (info.data["festivo_inicio"] < v):
                raise ValueError("festivo_inicio debe ser menor que festivo_fin")
        return v


class ZonaGeograficaCreate(ZonaGeograficaBase):
    pass


class ZonaGeograficaUpdate(ZonaGeograficaBase):
    pass


class ZonaGeograficaRead(ZonaGeograficaBase):
    id: UUID
    empresa_id: UUID

    model_config = ConfigDict(from_attributes=True)


