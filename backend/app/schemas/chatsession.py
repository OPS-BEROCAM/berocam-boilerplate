from __future__ import annotations

from datetime import datetime
from typing import Optional, List, Any, Dict
from uuid import UUID

from pydantic import BaseModel, Field, ConfigDict


# ========= Petición simple desde UI =========

class ChatRequest(BaseModel):
    message: str


# ========= Mensaje: creación (entrada a CRUD) =========

class ChatMessageCreate(BaseModel):
    """
    Esquema para crear un mensaje.
    - Mantiene `is_user` (compat) y permite `role` explícito.
    - `turn_index` y `message_seq` son opcionales: si no los pasas, el CRUD los calcula.
    - `provider_msg_id` permite idempotencia de webhooks (WhatsApp/Twilio).
    - Métricas de LLM (tokens/modelo/latencia) son opcionales y se usan en respuestas del assistant.
    - `meta_json` admite adjuntar info extra sin tocar el esquema.
    """
    content: str
    is_user: bool = True
    role: Optional[str] = None                    # "user" | "assistant" | "system" (si None, se infiere desde is_user)

    session_id: Optional[UUID] = None             # opcional (la API puede ignorarlo si ya conoce la sesión destino)

    # Turnos
    turn_index: Optional[int] = None              # 0..n (si None y es user => abre turno; si assistant => usa último)
    message_seq: Optional[int] = None             # 0 para user; 1..n para assistant/system

    # Canal / proveedor
    channel: Optional[str] = None                 # "whatsapp" | "web" | ...
    provider_msg_id: Optional[str] = None         # id del mensaje del proveedor para idempotencia (user)

    # Métricas LLM (normalmente en assistant)
    model_name: Optional[str] = None
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    total_tokens: Optional[int] = None
    latency_ms: Optional[int] = None

    # Extras
    meta_json: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Objeto libre; se serializa en DB"
    )


# ========= Mensaje: lectura (salida hacia UI / API) =========

class ChatMessageRead(BaseModel):
    """
    Esquema de lectura de mensaje.
    - Nuevos campos se marcan como opcionales para no romper versiones antiguas.
    """
    model_config = ConfigDict(from_attributes=True)  # Pydantic v2

    id: UUID
    session_id: UUID
    content: str
    is_user: bool
    created_at: datetime

    # Nuevos campos (opcionales por compat)
    role: Optional[str] = None
    turn_index: Optional[int] = None
    message_seq: Optional[int] = None
    channel: Optional[str] = None
    provider_msg_id: Optional[str] = None

    model_name: Optional[str] = None
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    total_tokens: Optional[int] = None
    latency_ms: Optional[int] = None

    meta_json: Optional[Dict[str, Any]] = None


# ========= Sesión: creación =========

class ChatSessionCreate(BaseModel):
    empresa_id: UUID
    canal: str
    canal_id: str
    canal_confirmado: bool = False
    user_id: Optional[UUID] = None


# ========= Sesión: lectura (incluye mensajes) =========

class ChatSessionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)  # Pydantic v2

    id: UUID
    empresa_id: UUID
    canal: str
    canal_id: str
    canal_confirmado: bool
    user_id: Optional[UUID]
    created_at: datetime

    # Evita lista mutable por defecto
    messages: List[ChatMessageRead] = Field(default_factory=list)

 

from typing import List, Optional
from pydantic import BaseModel
from uuid import UUID


class UnifiedSessionItem(BaseModel):
    """
    Elemento de la lista unificada de sesiones para monitorización y búsqueda.

    Los campos temporales se entregan en hora local de la empresa, con offset
    explícito en formato ISO 8601. La conversión de UTC a hora local se realiza
    en el servicio de negocio.
    """
    sesion_id: UUID
    user_id: Optional[UUID] = None
    user_full_name: Optional[str] = None
    canal: Optional[str] = None
    canal_id: Optional[str] = None
    created_at_iso: Optional[str] = None
    last_activity_iso: Optional[str] = None


class UnifiedSessionResponse(BaseModel):
    """
    Respuesta paginada para la lista unificada de sesiones.
    """
    items: List[UnifiedSessionItem]
    count: int
