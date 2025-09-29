from __future__ import annotations
from typing import TypedDict, Annotated, Optional, Dict, Any, List
from uuid import UUID
from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages
import operator

def deep_merge(a: Dict[str, Any], b: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(a)
    for k, v in b.items():
        if k in out and isinstance(out[k], dict) and isinstance(v, dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = v
    return out

# --- reducers ---
def replace_flags(_old: Optional[List[str]], new: Optional[List[str]]) -> List[str]:
    # Sobrescribe por completo las flags si el nodo devuelve nuevas
    return list(new or [])

def merge_refs(old: Optional[Dict[str, Any]], new: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Fusión profunda (deep merge) de referencias de estado (`refs`).

    - Si una clave de `new` no existe en `old`, se añade al resultado.
    - Si una clave de `new` ya existe en `old`:
      * Si ambos valores son diccionarios, se fusionan recursivamente.
      * En caso contrario, el valor de `new` sustituye al de `old`.
    - No modifica los diccionarios de entrada; siempre devuelve un nuevo dict.

    Ejemplo:
    --------
    old = {"address_ctx": {"address_list": [1, 2], "selected_address_id": "1"}}
    new = {"address_ctx": {"address_list": []}}

    merge_refs(old, new) =>
    {"address_ctx": {"address_list": [], "selected_address_id": "1"}}
    """

    res: Dict[str, Any] = dict(old or {})
    for k, v in (new or {}).items():
        if k in res and isinstance(res[k], dict) and isinstance(v, dict):
            res[k] = merge_refs(res[k], v)  # recursivo
        else:
            res[k] = v
    return res

def replace_list(_old: Optional[List[Any]], new: Optional[List[Any]]) -> List[Any]:
    return list(new or [])

class LGState(TypedDict, total=False):
    session_id: UUID
    empresa_id: UUID
    user_id: Optional[UUID]
    canal: str                  # "web" | "whatsapp" | ...
    lang: str                   # "es", "en", ...
    

    # Contexto no persistido (runnable)
    runnable: Dict [str, Any] 
    # Contexto para el LLM (lo que necesita saber del usuario)
    context: Annotated[Dict[str, Any], deep_merge]     # p.ej. {"contact_info": {...}, "timezone": "Europe/Madrid"}
    meta:    Annotated[Dict[str, Any], deep_merge]  # metadatos de traza/diagnóstico
    memory:  Annotated[Dict[str, Any], deep_merge]  # memoria a largo plazo (rolling_summary, etc)
    # Políticas dinámicas (controlan el gating de tools)
    policy: list[str]      # p.ej. {"require_contact_for_servicio","require_contact_for_anulacion"]}
    pending_tool_calls: Annotated[List[Dict[str, Any]], replace_list]
    # Banderas simples (estado operativo)
    flags: list [str]       # p.ej. {"contact_ok","confirmado"}

    # Historial conversacional (LangChain messages)
    messages: Annotated[List[BaseMessage], add_messages]

    # Referencias reutilizables entre nodos/turnos
    refs: Annotated[Dict[str, Any], merge_refs] 

    usage: Optional[Dict[str, int]]
    model_name: Optional[str]
    latency_ms: Optional[int]
