from __future__ import annotations

from typing import List, Optional
from pydantic import BaseModel, Field, ConfigDict, field_validator


class WorkflowKey(BaseModel):
    """
    Clave compuesta (pensada como PK/UNIQUE en BD).
    Por simplicidad y escalabilidad, usamos (procedure, priority).
    """
    model_config = ConfigDict(frozen=True)

    procedure: str = Field(..., min_length=1)
    priority: int = Field(..., ge=0)

    @field_validator("procedure")
    @classmethod
    def strip_procedure(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("procedure no puede estar vacío")
        return v


class WorkflowBase(BaseModel):
    procedure: str = Field(..., min_length=1, description="Nombre del procedure")
    flags: List[str] = Field(default_factory=list, description="Flags activas")
    priority: int = Field(..., ge=0, description="Orden/precedencia dentro del procedure")
    next_step: str = Field(..., min_length=1, description="Nombre del step/estado")

    @field_validator("procedure", "next_step")
    @classmethod
    def strip_nonempty(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("El campo no puede estar vacío")
        return v

    @field_validator("flags")
    @classmethod
    def normalize_flags(cls, v: List[str]) -> List[str]:
        # Limpia espacios, quita vacíos y dedup manteniendo orden
        cleaned: List[str] = []
        seen = set()
        for f in v or []:
            f2 = (f or "").strip()
            if not f2:
                continue
            if f2 not in seen:
                cleaned.append(f2)
                seen.add(f2)
        return cleaned


class WorkflowCreate(WorkflowBase):
    """Entrada para crear un registro."""
    pass


class WorkflowUpdate(BaseModel):
    """
    Patch parcial. No permitimos cambiar la PK (procedure, priority) en update,
    porque en BD sería un UPDATE de PK (posible, pero suele ser más complejo).
    """
    flags: Optional[List[str]] = None
    next_step: Optional[str] = Field(default=None, min_length=1)

    @field_validator("next_step")
    @classmethod
    def strip_step(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = v.strip()
        if not v:
            raise ValueError("step no puede estar vacío")
        return v

    @field_validator("flags")
    @classmethod
    def normalize_flags(cls, v: Optional[List[str]]) -> Optional[List[str]]:
        if v is None:
            return None
        cleaned: List[str] = []
        seen = set()
        for f in v:
            f2 = (f or "").strip()
            if not f2:
                continue
            if f2 not in seen:
                cleaned.append(f2)
                seen.add(f2)
        return cleaned


class WorkflowRead(WorkflowBase):
    """Salida (response_model)."""
    model_config = ConfigDict(from_attributes=True)


class WorkflowList(BaseModel):
    """Wrapper opcional para listas (útil para paginación futura)."""
    items: List[WorkflowRead]
