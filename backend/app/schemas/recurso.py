from pydantic import BaseModel, ConfigDict
from uuid import UUID
from datetime import date


class RecursoBase(BaseModel):
    zona_id: UUID
    nombre: str
    tipo_recurso: str
    periodo_inicio: date
    periodo_fin: date
    
    es_persona: bool = False
    telefono: str | None = None


class RecursoCreate(RecursoBase):
    pass


class RecursoUpdate(RecursoBase):
    pass


class RecursoRead(RecursoBase):
    id: UUID
    empresa_id: UUID

    model_config = ConfigDict(from_attributes=True)

