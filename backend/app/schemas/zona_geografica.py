from pydantic import BaseModel, ConfigDict
from uuid import UUID
from datetime import time


class ZonaGeograficaBase(BaseModel):
    nombre: str
    jornada_inicio: time
    jornada_fin: time


class ZonaGeograficaCreate(ZonaGeograficaBase):
    empresa_id: UUID


class ZonaGeograficaUpdate(ZonaGeograficaBase):
    pass


class ZonaGeograficaRead(ZonaGeograficaBase):
    id: UUID
    empresa_id: UUID

    model_config = ConfigDict(from_attributes=True)

