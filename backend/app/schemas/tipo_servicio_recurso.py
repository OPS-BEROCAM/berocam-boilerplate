from pydantic import BaseModel, ConfigDict
from uuid import UUID


class TipoServicioRecursoBase(BaseModel):
    opcion_servicio_id: UUID
    duracion: int  # en minutos
    buffer: int    # en minutos
    tipo_recurso: str
    cantidad: int


class TipoServicioRecursoCreate(TipoServicioRecursoBase):
    pass


class TipoServicioRecursoUpdate(TipoServicioRecursoBase):
    pass


class TipoServicioRecursoRead(TipoServicioRecursoBase):
    id: UUID
    model_config = ConfigDict(from_attributes=True)

