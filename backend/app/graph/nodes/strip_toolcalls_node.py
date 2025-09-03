# app/graph/nodes/strip_toolcalls_node.py
from __future__ import annotations
from typing import Any, Dict, List, Set
from langchain_core.messages import AIMessage, BaseMessage
from app.graph.state_types import LGState

def strip_toolcalls_node_factory(get_tools_from_state):
    def _node(state: LGState) -> Dict[str, Any]:
        msgs: List[BaseMessage] = state.get("messages", [])
        if not msgs or not isinstance(msgs[-1], AIMessage):
            return {"messages": []}  # nada que filtrar

        ai: AIMessage = msgs[-1]
        allowed_tools, _, _ = get_tools_from_state(state)
        allowed_names: Set[str] = {getattr(t, "name", "") for t in allowed_tools}

        tcalls = ai.tool_calls or []
        if not tcalls:
            return {"messages": []}

        filtered = [tc for tc in tcalls if (tc.get("name") in allowed_names)]
        if len(filtered) == len(tcalls):
            return {"messages": []}

        new_ai = AIMessage(
            content=ai.content,
            additional_kwargs=ai.additional_kwargs,
            response_metadata=getattr(ai, "response_metadata", None),
            id=getattr(ai, "id", None),
            tool_calls=filtered,
        )
        # DEVOLVER SOLO EL DELTA
        return {"messages": [new_ai]}

    return _node
