from __future__ import annotations
from typing import TypedDict, Annotated, Optional, Dict, Any, List
from uuid import UUID
from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages

# --- reducers ---
def replace_flags(_old: Optional[List[str]], new: Optional[List[str]]) -> List[str]:
    # Sobrescribe por completo las flags si el nodo devuelve nuevas
    return list(new or [])

def merge_refs(old: Optional[Dict[str, Any]], new: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    res = dict(old or {})
    res.update(new or {})
    return res

class LGState(TypedDict, total=False):
    session_id: UUID
    empresa_id: UUID
    user_id: Optional[UUID]
    canal: str
    lang: str

    runnable: Dict[str, Any]
    context: Dict[str, Any]
    policy: List[str]

    flags: Annotated[List[str], replace_flags]
    refs: Annotated[Dict[str, Any], merge_refs]

    messages: Annotated[List[BaseMessage], add_messages]

    usage: Optional[Dict[str, int]]
    model_name: Optional[str]
    latency_ms: Optional[int]
