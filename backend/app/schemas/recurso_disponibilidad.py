from typing import Optional, List
from uuid import UUID
from datetime import time
from pydantic import BaseModel, Field, ConfigDict

class RecursoDisponibilidadBase(BaseModel):
    dia_semana: int = Field(ge=0, le=6)
    habil: bool = False
    hora_inicio: Optional[time] = None
    hora_fin: Optional[time] = None

class RecursoDisponibilidadCreate(RecursoDisponibilidadBase):
    pass

class RecursoDisponibilidadUpdate(RecursoDisponibilidadBase):
    pass

class RecursoDisponibilidadRead(RecursoDisponibilidadBase):
    id: UUID
    empresa_id: UUID
    recurso_id: UUID
    model_config = ConfigDict(from_attributes=True)

class RecursoDisponibilidadUpsertRequest(BaseModel):
    items: List[RecursoDisponibilidadBase]
