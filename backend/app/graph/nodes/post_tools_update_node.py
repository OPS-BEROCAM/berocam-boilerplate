# app/graph/nodes/post_tools_update_node.py
from __future__ import annotations
from typing import Dict, Any, List, Optional
from langchain_core.messages import AIMessage, ToolMessage, BaseMessage
from app.graph.state_types import LGState
from app.graph.post_tools_handlers import POST_TOOL_HANDLERS, _as_payload_dict

def post_tools_update_node(state: LGState) -> Dict[str, Any]:
    flags: List[str] = list(state.get("flags") or [])
    refs: Dict[str, Any] = dict(state.get("refs") or {})

    # ---------- FAST PATH: usar señales del tools_node en este mismo turno ----------
    if state.get("had_tool_messages"):
        name = (state.get("last_tool_name") or "")
        payload = _as_payload_dict(state.get("last_tool_payload"))
        print(f"[post_tools_update][fast] name={name} status={(payload or {}).get('status')} BEFORE flags={flags} refs={list(refs.keys())}")
        handler = POST_TOOL_HANDLERS.get(name)
        if handler:
            try:
                res = handler(payload, flags, refs) or {}
                flags = list(res.get("flags", flags) or flags)
                refs = dict(res.get("refs", refs) or refs)
            except Exception as e:
                print(f"[post_tools_update][fast] handler error for {name}: {e}")
        print(f"[post_tools_update][fast] AFTER flags={flags} refs={list(refs.keys())}")
        return {"flags": flags, "refs": refs}

    # ---------- FALLBACK: escanear mensajes desde el último AI ----------
    msgs: List[BaseMessage] = state.get("messages", [])
    if not msgs:
        return {}

    last_ai_idx: Optional[int] = None
    for i in range(len(msgs) - 1, -1, -1):
        if isinstance(msgs[i], AIMessage):
            last_ai_idx = i
            break
    if last_ai_idx is None:
        return {}

    tool_msgs: List[ToolMessage] = [m for m in msgs[last_ai_idx + 1:] if isinstance(m, ToolMessage)]
    if not tool_msgs:
        return {}

    print(f"[post_tools_update][scan] BEFORE flags={flags} refs={list(refs.keys())} tools={len(tool_msgs)}")
    for tm in tool_msgs:
        name = getattr(tm, "name", None) or ""
        payload = _as_payload_dict(tm.content)
        handler = POST_TOOL_HANDLERS.get(name)
        if handler:
            try:
                res = handler(payload, flags, refs) or {}
                flags = list(res.get("flags", flags) or flags)
                refs = dict(res.get("refs", refs) or refs)
            except Exception as e:
                print(f"[post_tools_update][scan] handler error for {name}: {e}")
    print(f"[post_tools_update][scan] AFTER  flags={flags} refs={list(refs.keys())}")
    
    has_all = (
    "client_available" in flags
    and "address_available" in flags
    and "order_available" in flags
)
    if has_all and "orden_creada" not in flags:
        if "pending_confirmation" not in flags:
            flags.append("pending_confirmation")
    return {"flags": flags, "refs": refs}
