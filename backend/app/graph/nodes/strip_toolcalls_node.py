# app/graph/nodes/strip_toolcalls_node.py
from __future__ import annotations
from typing import Any, Dict, List, Set
from langchain_core.messages import AIMessage, BaseMessage
import logging
from app.graph.utils.logger import log_messages_types   

def strip_toolcalls_node_factory(get_tools_from_state):
    """
    - tools_all: lista completa de tools registradas (para conocer sus nombres).
    - allowed_tools_fn: tu función _allowed_tools(state, tools_all) -> List[Tool]
      (ya implementada ). Aquí solo la reutilizamos.
    """

    

    def _node(state: LGState) -> Dict[str, Any]:
        db = state["runnable"]["db"]
        log = state["runnable"]["logger"] or logging.getLogger(__name__)
        
        msgs: List[BaseMessage] = state.get("messages", [])
        if not msgs or not isinstance(msgs[-1], AIMessage):
            return {"messages": []}  # nada que filtrar

        ai: AIMessage = msgs[-1]
        allowed_tools, prohibidas, obligadas = get_tools_from_state(state)
        # 1) Nombres permitidos ESTE turno (tu gating)
        allowed_names: Set[str] = {getattr(t, "name", "") for t in allowed_tools}

        # Si no hay tool_calls, no hacemos nada
        tcalls = ai.tool_calls or []
        if not tcalls:
            print("Sin llamadas a TOOLS")
            return {"messages": []}

        # 2) Filtra: solo deja tool_calls cuyo name esté permitido
        filtered = [tc for tc in tcalls if tc.get("name") in allowed_names]

        # Si no cambia nada, no toques el mensaje
        if len(filtered) == len(tcalls):
           
            return {"messages": []}
        
        log.info("MENSAJES ANTE DEL FILTRADO")
        log_messages_types(log,state)        

        # 3) Sustituye el último AIMessage por una copia con tool_calls filtradas
        new_ai = AIMessage(
            content=ai.content,
            additional_kwargs=ai.additional_kwargs,
            response_metadata=getattr(ai, "response_metadata", None),
            id=getattr(ai, "id", None),
            tool_calls=filtered,
        )
        log.info("MENSAJES DESPUÉS DEL FILTRADO")
        log_messages_types(log,state)
        return {"messages": msgs[:-1] + [new_ai]}

    return _node
