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
    "rendering",
    "system_extra",
]

# Opcional, si expones un lookup con fusión
MergeMode = Literal["override", "concat"]


# -----------------------------
# Esquemas auxiliares
# -----------------------------

class PromptBlockNewVersionRequest(BaseModel):
    """
    Petición para crear una nueva versión a partir de un prompt existente.
    """
    content: str
    version_name: Optional[str] = None
    version_comment: Optional[str] = None
    activate: bool = False


# -----------------------------
# Esquemas base
# -----------------------------

class PromptBlockBase(BaseModel):
    """
    Esquema común para bloques de prompt.

    - empresa_id: None => bloque base (genérico para todos los tenants)
    - agent: tipo de agente (ej. 'orchestrator', 'knowledge', 'tools', ...)
    - kind: tipo de bloque (validado por Literal PBKind)
    - locale: 'es-DO' | 'es' | None  (puedes dejar de usarlo en UI si quieres)
    - version: versionado manual (para rollback/A/B)
    - is_approved: indica si la versión ha sido funcionalmente aprobada
    - is_active: marca qué versión es la que está activa en runtime
    - order_index: orden relativo dentro del prompt del agente
    - content: texto o JSON (según 'kind')
    """
    empresa_id: Optional[UUID] = Field(
        None,
        description="NULL = bloque base genérico",
    )
    kind: PBKind = Field(..., description="Tipo de bloque de prompt")
    agent: Optional[str] = Field(
        None,
        max_length=40,
        description="Identificador lógico del agente (orchestrator, knowledge, tools, ...)",
    )
    pattern: str = Field(
        "default",
        max_length=80,
        description="Identificador del grafo/langraph asociado (patrón de agentes)",
    )
    procedimiento: str = Field(
        "default",
        max_length=80,
        description="Procedimiento/flujo dentro del patrón",
    )
    locale: Optional[str] = Field(
        None,
        max_length=16,
        description="Ej. 'es-DO', 'es' o None",
    )
    version: int = Field(
        1,
        ge=1,
        description="Versionado manual (>=1)",
    )
    is_approved: bool = Field(
        False,
        description="Marca si la versión está aprobada y lista para ser activada",
    )
    is_active: bool = Field(
        True,
        description="Soft enable/disable para lookup",
    )
    order_index: int = Field(
        0,
        ge=0,
        description="Orden relativo dentro del prompt del agente",
    )
    content: str = Field(
        ...,
        description="Texto del bloque o JSON (ej. tools_catalog)",
    )
    version_comment: Optional[str] = None
    version_name: Optional[str] = None

    @field_validator("locale")
    @classmethod
    def normalize_locale(cls, v: Optional[str]) -> Optional[str]:
        """
        Normaliza el locale:
        - "" -> None
        - trim espacios
        """
        if v is None:
            return None
        v = v.strip()
        return v or None

    @field_validator("agent")
    @classmethod
    def normalize_agent(cls, v: Optional[str]) -> Optional[str]:
        """
        Normaliza el agent:
        - "" -> None
        - trim espacios
        """
        if v is None:
            return None
        v = v.strip()
        return v or None

    @field_validator("pattern")
    @classmethod
    def normalize_pattern(cls, v: str) -> str:
        """
        Pattern es obligatorio y define el grafo LangGraph asociado.
        """
        if v is None:
            raise ValueError("pattern es obligatorio")
        v = v.strip()
        if not v:
            raise ValueError("pattern no puede estar vacío")
        return v

    @field_validator("procedimiento")
    @classmethod
    def normalize_procedimiento(cls, v: str) -> str:
        if v is None:
            return "default"
        v = v.strip()
        if not v:
            return "default"
        return v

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

    Recomendación de negocio:
    - Si insertas un bloque 'activo' para (empresa, agent, kind, locale),
      desactiva los activos anteriores en la capa de servicio (ya lo
      estamos haciendo en el CRUD).
    """
    pass


class PromptBlockUpdate(BaseModel):
    """
    Payload para actualizar un bloque (parcial).

    - No permitimos cambiar 'kind' (si lo necesitas, crea otro bloque).
    - locale: "" => None
    - agent no se expone aquí para evitar cambiarlo una vez creado
      (si necesitas mover un bloque de agente, mejor crear uno nuevo).
    """
    locale: Optional[str] = Field(None, max_length=16)
    is_active: Optional[bool] = None
    is_approved: Optional[bool] = None
    content: Optional[str] = None
    version_comment: Optional[str] = None
    version_name: Optional[str] = None
    order_index: Optional[int] = Field(None, ge=0)
    pattern: Optional[str] = Field(
        None,
        max_length=80,
        description="Identificador de grafo/langraph asociado",
    )
    procedimiento: Optional[str] = Field(
        None,
        max_length=80,
        description="Procedimiento/flujo dentro del patrón",
    )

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

    @field_validator("pattern")
    @classmethod
    def normalize_pattern(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = v.strip()
        if not v:
            raise ValueError("pattern no puede estar vacío si se incluye en el update")
        return v

    @field_validator("procedimiento")
    @classmethod
    def normalize_procedimiento(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = v.strip()
        if not v:
            return "default"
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
# Esquemas de filtro / lookup
# -----------------------------

class PromptBlockQuery(BaseModel):
    """
    Filtro para listados/búsquedas en API (GET /prompt-blocks).
    """
    empresa_id: Optional[UUID] = None
    kind: Optional[PBKind] = None
    agent: Optional[str] = Field(
        None,
        max_length=40,
        description="Agente (orchestrator, knowledge, tools, ...)",
    )
    procedimiento: Optional[str] = Field(
        None,
        description="Procedimiento/flujo dentro del patrón",
    )
    locale: Optional[str] = None
    is_active: Optional[bool] = None
    is_approved: Optional[bool] = None
    pattern: Optional[str] = Field(
        None,
        description="Filtrar por patrón/langraph asociado",
    )
    content_query: Optional[str] = Field(
        None,
        description="Buscar texto dentro del contenido del promptblock",
    )
    limit: int = Field(100, gt=0, le=500)
    offset: int = Field(0, ge=0)

    @field_validator("locale")
    @classmethod
    def normalize_locale(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = v.strip()
        return v or None

    @field_validator("agent")
    @classmethod
    def normalize_agent(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = v.strip()
        return v or None

    @field_validator("pattern")
    @classmethod
    def normalize_pattern(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = v.strip()
        return v or None

    @field_validator("procedimiento")
    @classmethod
    def normalize_procedimiento(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = v.strip()
        return v or None

    @field_validator("content_query")
    @classmethod
    def normalize_content_query(cls, v: Optional[str]) -> Optional[str]:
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
    pattern: Optional[str] = Field(
        None,
        description="Grafo/langraph a usar para la construcción del prompt",
    )
    agent: Optional[str] = Field(
        None,
        description="Agente lógico (orchestrator, knowledge...)",
    )
    kind: Optional[str] = Field(
        None,
        description="Tipo de bloque (system_core, style, tactical, ...)",
    )
    procedimiento: Optional[str] = Field(
        None,
        description="Procedimiento/flujo dentro del patrón",
    )
    
    merge_system: MergeMode ="concat"
    merge_style: MergeMode = "concat"    # style: base + empresa
    merge_tactical: MergeMode = "concat" # tactical: base + empresa
    # system_core suele ser override (empresa o base)
    include_service_catalog: bool = False  # knowledge opcional por turno
