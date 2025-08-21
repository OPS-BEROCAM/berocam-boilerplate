
from __future__ import annotations
from typing import TypedDict, Annotated, Optional, Dict, Any, List
from uuid import UUID
from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages

class LGState(TypedDict, total=False):

    # Diccionario que contempla el estado de cada turno
     
    # Identidad / metadatos
    session_id: UUID
    empresa_id: UUID
    user_id: Optional[UUID]
    canal: str                  # "web" | "whatsapp" | ...
    lang: str                   # "es", "en", ...

    # Contexto no persistido (runnable)
    runnable: Dict [str, Any] 
    # Contexto para el LLM (lo que necesita saber del usuario)
    context: Dict[str, Any]     # p.ej. {"contact_info": {...}, "timezone": "Europe/Madrid"}

    # Políticas dinámicas (controlan el gating de tools)
    policy: list[str]      # p.ej. {"require_contact_for_servicio","require_contact_for_anulacion"]}

    # Banderas simples (estado operativo)
    flags: list [str]       # p.ej. {"contact_ok","confirmado"}

    # Historial conversacional (LangChain messages)
    messages: Annotated[List[BaseMessage], add_messages]

    # Métricas (para observabilidad/persistencia)
    usage: Optional[Dict[str, int]]     # {"prompt_tokens":..., "completion_tokens":..., "total_tokens":...}
    model_name: Optional[str]
    latency_ms: Optional[int]
