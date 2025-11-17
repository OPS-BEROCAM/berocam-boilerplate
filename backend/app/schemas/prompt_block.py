# app/schemas/prompt_block.py
from __future__ import annotations

from uuid import UUID
from datetime import datetime
from pydantic import BaseModel, Field, field_validator
from typing import Optional, Literal

# -----------------------------
# Tipos y constantes de dominio
# -----------------------------



# Tipos válidos de bloque (alineado con tu modelo/DDL)
PBKind = Literal[
    "system_core",
    "style",
    "tactical",
    "service_catalog",
    "tools_catalog",
    "system_extra",
]

# Opcional, si expones un lookup con fusión
MergeMode = Literal["override", "concat"]


# -----------------------------
# Esquemas base
# -----------------------------

class PromptBlockNewVersionRequest(BaseModel):
    """
    Petición para crear una nueva versión a partir de un prompt existente.
    """
    content: str
    version_name: Optional[str] = None
    version_comment: Optional[str] = None
    activate: bool = False



class PromptBlockBase(BaseModel):
    """
    Esquema común para bloques de prompt.
    - empresa_id: None => bloque base (genérico)
    - kind: tipo de bloque (validado por Literal)
    - locale: 'es-DO' | 'es' | None
    - version: versionado manual (para rollback/A/B)
    - is_active: soft-enable en lookups
    - content: texto o JSON (según 'kind')
    """
    empresa_id: Optional[UUID] = Field(None, description="NULL = bloque base genérico")
    kind: PBKind
    locale: Optional[str] = Field(
        None, max_length=16, description="Ej. 'es-DO', 'es' o None"
    )
    version: int = Field(1, ge=1, description="Versionado manual (>=1)")
    is_active: bool = Field(True, description="Soft enable/disable para lookup")
    content: str = Field(..., description="Texto del bloque o JSON (tools_catalog)")
    version_comment: Optional[str] = None
    version_name: Optional[str] = None

    @field_validator("locale")
    @classmethod
    def normalize_locale(cls, v: Optional[str]) -> Optional[str]:
        """
        Normaliza el locale:
        - "" -> None
        - trim espacios
        - minúsculas recomendadas (no obligatorio)
        """
        if v is None:
            return None
        v = v.strip()
        return v or None

    @field_validator("content")
    @classmethod
    def must_not_be_empty(cls, v: str) -> str:
        """
        Evita guardar bloques vacíos (ayuda a detectar errores de carga/edición).
        """
        if not v or not v.strip():
            raise ValueError("content no puede estar vacío")
        return v


class PromptBlockCreate(PromptBlockBase):
    """
    Payload para crear un bloque.
    - Recomendación de negocio: si insertas un bloque 'activo' para (empresa,kind,locale),
      desactiva los activos anteriores (hazlo en capa de servicio/trigger).
    """
    pass


class PromptBlockUpdate(BaseModel):
    """
    Payload para actualizar un bloque (parcial).
    - No permitimos cambiar 'kind' por seguridad de dominio (si lo necesitas, crea otro bloque).
    - locale: "" => None
    """
    locale: Optional[str] = Field(None, max_length=16)
    is_active: Optional[bool] = None
    content: Optional[str] = None
    version_comment: Optional[str] = None
    version_name: Optional[str] = None   # ← NUEVO

    @field_validator("locale")
    @classmethod
    def normalize_locale(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = v.strip()
        return v or None

    @field_validator("content")
    @classmethod
    def must_not_be_empty_if_provided(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        if not v.strip():
            raise ValueError("content no puede ser vacío si se incluye en el update")
        return v


class PromptBlockOut(PromptBlockBase):
    """
    Respuesta/DTO de un bloque almacenado.
    """
    id: UUID
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


# -----------------------------
# Esquemas auxiliares (opcionales)
# -----------------------------

class PromptBlockQuery(BaseModel):
    """
    Filtro para listados/búsquedas en API (GET /prompt-blocks).
    """
    empresa_id: Optional[UUID] = None
    kind: Optional[PBKind] = None
    locale: Optional[str] = None
    is_active: Optional[bool] = None
    limit: int = Field(100, gt=0, le=500)
    offset: int = Field(0, ge=0)

    @field_validator("locale")
    @classmethod
    def normalize_locale(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = v.strip()
        return v or None


class PromptLookupRequest(BaseModel):
    """
    Request para tu servicio de 'lookup' (empresa->bloques),
    útil si expones un endpoint de ensamblado por slots.
    """
    empresa_id: Optional[UUID] = None   # None => usar base
    locale: Optional[str] = None        # Ej. 'es-DO'; si None, usa locale_default de empresa si lo tienes
    merge_style: MergeMode = "concat"   # style: base + empresa
    merge_tactical: MergeMode = "concat" # tactical: base + empresa
    # system_core suele ser override (empresa o base)
    include_service_catalog: bool = False  # knowledge opcional por turno
