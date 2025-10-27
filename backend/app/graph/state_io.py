# app/graph/state_io.py
from __future__ import annotations
from typing import Any, Dict, List, Tuple, Optional

from langchain_core.messages import (
    BaseMessage,
    HumanMessage,
    AIMessage,
    SystemMessage,
    ToolMessage,
)

# ---------------------------------------------------------------------
# Serialización robusta de mensajes (independiente de helpers internos)
# ---------------------------------------------------------------------

def _serialize_message(msg: BaseMessage) -> Dict[str, Any]:
    """
    Convierte un BaseMessage en un dict serializable estable.
    Soporta Human, AI (incl. tool_calls), System y ToolMessage.
    """
    base = {
        "type": msg.type,                  # "human" | "ai" | "system" | "tool" | ...
        "content": msg.content,
        "name": getattr(msg, "name", None),
        "additional_kwargs": getattr(msg, "additional_kwargs", {}) or {},
    }

    # AIMessage: preserva tool_calls si existen
    if isinstance(msg, AIMessage):
        tool_calls = getattr(msg, "tool_calls", None)
        if tool_calls:
            # cada tool_call suele tener {"name","args","id"} (según proveedor)
            base["tool_calls"] = [
                {
                    "name": tc.get("name"),
                    "args": tc.get("args"),
                    "id": tc.get("id"),
                    # algunos providers añaden "type" o "function" → los dejamos pasar si vienen
                    **{k: v for k, v in tc.items() if k not in {"name", "args", "id"}},
                }
                for tc in tool_calls
            ]
    # ToolMessage: guarda la referencia a tool_call_id si aplica
    if isinstance(msg, ToolMessage):
        base["tool_call_id"] = getattr(msg, "tool_call_id", None)

    return base


def _deserialize_message(d: Dict[str, Any]) -> BaseMessage:
    """
    Reconstruye un BaseMessage desde el dict serializado por _serialize_message().
    """
    mtype = d.get("type")
    content = d.get("content")
    name = d.get("name")
    ak = d.get("additional_kwargs") or {}

    if mtype == "human":
        return HumanMessage(content=content, additional_kwargs=ak)
    if mtype == "system":
        return SystemMessage(content=content, additional_kwargs=ak)
    if mtype == "tool":
        # ToolMessage(content=..., tool_call_id=..., name=optional)
        return ToolMessage(
            content=content,
            tool_call_id=d.get("tool_call_id"),
            name=name,
            additional_kwargs=ak,
        )
    if mtype == "ai":
        # AIMessage(content=..., tool_calls=[...])
        msg = AIMessage(content=content, additional_kwargs=ak)
        tool_calls = d.get("tool_calls")
        if tool_calls:
            # dejamos la estructura tal cual; los modelos modernos la entienden
            msg.tool_calls = tool_calls  # type: ignore[attr-defined]
        # algunos providers usan "function_call" legacy; si existiera, puedes mapearlo aquí
        return msg

    # Fallback: si aparece un tipo nuevo, regrésalo como Human para no romper
    # (o podrías crear una clase genérica, pero Human es aceptable como backup)
    return HumanMessage(content=content, additional_kwargs=ak)


def _messages_to_wire(messages: List[BaseMessage]) -> List[Dict[str, Any]]:
    return [_serialize_message(m) for m in messages]


def _messages_from_wire(items: List[Dict[str, Any]]) -> List[BaseMessage]:
    return [_deserialize_message(d) for d in items]


# ---------------------------------------------------------------------
# Snapshot helpers (dict <-> estado vivo)
# ---------------------------------------------------------------------

def to_snapshot_dict(
    *,
    messages: List[BaseMessage],
    context: Dict[str, Any] | None = None,
    policy: list[str]| None = None,
    flags: list[str] | None = None,
    meta: Dict[str, Any] | None = None,
    refs: Dict[str, Any] | None = None,
    memory: Dict[str, Any] | None = None,
    pending_tool_calls: list[dict[str, Any]]| None = None,
) -> Dict[str, Any]:
    """
    Convierte el estado vivo (con mensajes-objeto) a un dict serializable.
    El CRUD hará json.dumps(state) y persistirá en la columna state_json.
    """
    return {
        "messages": _messages_to_wire(messages),
        "context": context or {},
        "policy": policy or {},
        "flags":  flags  or [],
        "meta":   meta   or {},
        "refs": refs or {},
        "memory": memory or {   },
        "pending_tool_calls": pending_tool_calls or []
    }


def from_snapshot_dict(
    snap: Optional[Dict[str, Any]]
) -> Tuple[List[BaseMessage], Dict[str, Any], Dict[str, Any], Dict[str, Any], Dict[str, Any], Dict[str, Any], Dict[str, Any],list[Dict[str,Any]]]:
    """
    Reconstruye el estado vivo desde el dict que devuelve el CRUD.
    Devuelve: (messages, context, policy, flags, meta)
    """
    if not snap:
        return [], {}, {}, {}, {}, {}, {},[]
    messages = _messages_from_wire(snap.get("messages", []))
    context  = dict(snap.get("context", {}))
    policy   = dict(snap.get("policy",  {}))
    flags    = list(snap.get("flags",   []))
    meta     = dict(snap.get("meta",    {}))
    refs  = dict(snap.get("refs", {}))   
    memory   = dict(snap.get("memory",   {}))
    pending_tool_calls  = list(snap.get("pending_tool_calls",[]))
    return messages, context, policy, flags, meta, refs, memory, pending_tool_calls
 

from copy import deepcopy

PERSIST_BLACKLIST = {"runnable"}  # keys que NUNCA se persisten

def pack_persistent_state(state: dict) -> dict:
    """Devuelve el dict listo para JSON sin objetos runtime."""
    slim: Dict[str, Any] = {k: state.get(k) for k in state if k not in PERSIST_BLACKLIST}
   
    return slim

def unpack_persistent_state(snap: dict, runtime_ctx: dict) -> dict:
    """Reconstruye el state uniendo snapshot + runtime."""
    state = deepcopy(snap) if snap else {}
    state["runnable"] = runtime_ctx or {}
    return state