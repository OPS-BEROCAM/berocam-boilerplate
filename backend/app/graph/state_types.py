from __future__ import annotations
from typing import TypedDict, Annotated, Optional, Dict, Any, List, Set, Tuple, Iterable
from uuid import UUID
from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages
import operator
# Rutas cuya rama debe REEMPLAZARSE por completo (no deep-merge)
DEFAULT_REPLACE_PATHS: Set[Tuple[str, ...]] = {
    ("address_ctx", "user_ctx","order_ctx","client_ctx"),
    # añade aquí otras vistas volátiles si quieres:
    # ("views", "orders"),
    # ("views", "accounts"),
}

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

def merge_refs(
    old: Optional[Dict[str, Any]],
    new: Optional[Dict[str, Any]],
    *,
    replace_paths: Iterable[Tuple[str, ...]] = DEFAULT_REPLACE_PATHS,
    _path: Tuple[str, ...] = (),
) -> Dict[str, Any]:
    """
    Deep-merge con REEMPLAZO TOTAL para ciertas rutas (por ejemplo views.address).
    - Si path ∈ replace_paths -> res[path] = new[path] (sustitución completa).
    - Si ambos valores son dict -> merge recursivo.
    - En el resto de casos -> new sobreescribe old.
    """
    if not new:
        return dict(old or {})

    res: Dict[str, Any] = dict(old or {})
    replace_set = set(replace_paths)

    for k, v in new.items():
        path = _path + (k,)
        if path in replace_set:
            res[k] = v                      # <-- REPLACE total de la rama
            continue

        ov = res.get(k)
        if isinstance(ov, dict) and isinstance(v, dict):
            res[k] = merge_refs(ov, v, replace_paths=replace_set, _path=path)
        else:
            res[k] = v                      # listas y escalares se reemplazan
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
