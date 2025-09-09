from __future__ import annotations
from typing import Dict, Any, List
from langchain_core.messages import BaseMessage, ToolMessage
from app.graph.post_tools_handlers import POST_TOOL_HANDLERS, _payload_dict
import logging
import ast, re, json
from app.graph.utils.logger import log_messages_types   

def parse_tool_output_str(s: str) -> dict:
    # Cambia UUID('...') → '...'
    s = re.sub(r"UUID\('([0-9a-fA-F-]{36})'\)", r"'\1'", s)
    # Convierte el repr de Python a objeto real (sin ejecutar código arbitrario)
    try:
        obj = ast.literal_eval(s)
    except:
        print(f"Error en objeto: {s}")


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
        
       
        payload = _payload_dict(parse_tool_output_str(tm.content))
        if payload is None:
            continue
        result = handler(payload, flags, refs) or {}
        # fusiona devoluciones (evita reemplazar diccionarios enteros)
        flags = result.get("flags")
        nr = result.get("refs")
 
        if isinstance(nr, dict):
            refs.update(nr)
     
    log = state["runnable"]["logger"] or logging.getLogger(__name__)
    log.info("Mi contexto actual es: %s y voy a añadir %d mensajes a los %d iniciales",json.dumps(state["context"], ensure_ascii=False), 0,len(state["messages"]))
    log_messages_types(log,state)
    # 4) Devuelve solo parches
    return {"flags": flags, "refs": refs}

