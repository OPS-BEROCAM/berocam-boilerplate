from typing import Optional
from uuid import UUID
from pydantic import BaseModel, Field,ConfigDict



class DireccionClienteBase(BaseModel):
    etiqueta: Optional[str] = Field(None, max_length=120)
    descripcion: Optional[str] = Field(None)
    calle: Optional[str] = Field(None, max_length=128)
    numero_calle: Optional[int]
    unidad: Optional[str] = Field(None, max_length=64)
    nombre_edificio: Optional[str] = Field(None, max_length=128)
    referencia: Optional[str] = Field(None, max_length=128)
    sector: Optional[str] = Field(None, max_length=128)
    poblacion: Optional[str] = Field(None, max_length=128)
    provincia: Optional[str] = Field(None, max_length=128)
    codigo_postal: Optional[str] = Field(None, max_length=20)
    zona_asignada: Optional[UUID] = None


class DireccionClienteCreate(DireccionClienteBase):
    cliente_id: UUID
    


class DireccionClienteUpdate(DireccionClienteBase):
    etiqueta: Optional[str] = None
    descripcion: Optional[str] = None
    calle: Optional[str] = None
    numero_calle: Optional[int] = None
    unidad: Optional[str] = None
    nombre_edificio: Optional[str] = None
    referencia: Optional[str] = None
    sector: Optional[str] = None
    poblacion: Optional[str] = None
    provincia: Optional[str] = None
    codigo_postal: Optional[str] = None
    zona_asignada: Optional[UUID] = None


class DireccionClienteRead(DireccionClienteBase):
    id: UUID
    cliente_id: UUID
    empresa_id: UUID

    model_config = ConfigDict(
        from_attributes=True
    )
    model_config = ConfigDict(from_attributes=True)
