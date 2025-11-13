# app/graph/tools_schemas/edificios.py
from typing import List, Optional
from pydantic import BaseModel, Field

class ListarEdificiosArgs(BaseModel):
    empresa_id: Optional[str] = Field(
        default=None,
        description=(
            "UUID de la empresa a la que pertenecen los edificios. "
            "Si no se indica, se usará la empresa del contexto."
        ),
    )
    filtro_nombre: Optional[str] = Field(
        default=None,
        description=(
            "Texto opcional para filtrar edificios por nombre "
            "(búsqueda parcial, sin distinguir mayúsculas)."
        ),
    )

class EdificioItem(BaseModel):
    id: str = Field(..., description="UUID del edificio")
    nombre: str = Field(..., description="Nombre del edificio")
    descripcion: Optional[str] = Field(
        default=None, description="Descripción del edificio, si existe."
    )

class ListarEdificiosResult(BaseModel):
    edificios: List[EdificioItem]

class CrearEdificioArgs(BaseModel):
    empresa_id: Optional[str] = Field(
        default=None,
        description=(
            "UUID de la empresa en la que se creará el edificio. "
            "Si no se indica, se usará la empresa del contexto."
        ),
    )
    nombre: str = Field(..., description="Nombre del nuevo edificio o instalación.")
    descripcion: Optional[str] = Field(
        default=None,
        description="Descripción o notas internas del edificio (opcional).",
    )

class CrearEdificioResult(EdificioItem):
    pass
