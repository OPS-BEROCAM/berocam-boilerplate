from __future__ import annotations
from typing import Dict, Any, List
from langchain_core.messages import BaseMessage, ToolMessage
from app.graph.post_tools_handlers import POST_TOOL_HANDLERS, _payload_dict

def post_tools_update_node(state: Dict[str, Any]) -> Dict[str, Any]:
    """
    Procesa TODAS las ToolMessage consecutivas al final de 'messages'
    (la racha que ha generado el último ToolNode) y actualiza flags/refs.
    """
    messages: List[BaseMessage] = state["messages"]
    if not messages:
        return {}

    # 1) Encuentra el tramo final de ToolMessages consecutivos
    i = len(messages) - 1
    tail: List[ToolMessage] = []
    while i >= 0 and isinstance(messages[i], ToolMessage):
        tail.append(messages[i])  # se acumulan en orden inverso
        i -= 1
    if not tail:
        return {}

    tail.reverse()  # ahora en orden cronológico

    # 2) Carga estado actual
    flags = list(state.get("flags") or [])
    refs  = dict(state.get("refs")  or {})

    # 3) Despacha cada ToolMessage a su handler (si existe)
    for tm in tail:
        name = getattr(tm, "name", "") or ""
        handler = POST_TOOL_HANDLERS.get(name)
        if not handler:
            continue
        payload = _payload_dict(tm.content)
        result = handler(payload, flags, refs) or {}
        # fusiona devoluciones (evita reemplazar diccionarios enteros)
        nf = result.get("flags")
        nr = result.get("refs")
        if isinstance(nf, dict):
            flags.update(nf)
        if isinstance(nr, dict):
            refs.update(nr)

    # 4) Devuelve solo parches
    return {"flags": flags, "refs": refs}
