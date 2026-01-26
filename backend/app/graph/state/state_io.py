# app/graph/state_io.py
from __future__ import annotations
from typing import Any, Dict, List, Tuple, Optional

import json


from langchain_core.messages import (
    BaseMessage,
    HumanMessage,
    AIMessage,
    SystemMessage,
    ToolMessage,
)

from langchain_core.messages import (
    BaseMessage,
    messages_to_dict,
    messages_from_dict,
)
from typing import List, Dict, Any

# ---------------------------------------------------------------------
# Serialización robusta de mensajes (independiente de helpers internos)
# ---------------------------------------------------------------------



from langchain_core.messages import (
    BaseMessage,
    HumanMessage,
    AIMessage,
    SystemMessage,
    ToolMessage,
)

# -------- helpers --------

def _to_str_content(x: Any) -> str:
    if x is None:
        return ""
    if isinstance(x, str):
        return x
    try:
        return json.dumps(x, ensure_ascii=False, separators=(",", ":"))
    except Exception:
        return str(x)

def _norm_tool_calls(tcs: Any) -> List[Dict[str, Any]]:
    """
    Normaliza tool_calls a una lista de dicts con claves estables:
    - id (str), name (str), arguments (str JSON).
    Acepta variantes con 'args' dict, o formato OpenAI {'function':{...}}.
    """
    out: List[Dict[str, Any]] = []
    if not tcs:
        return out
    for tc in tcs:
        if tc is None:
            continue
        # posibles formas
        if isinstance(tc, dict):
            tid = tc.get("id")
            # OpenAI style: {"type":"function","function":{"name":...,"arguments":...}}
            if "function" in tc and isinstance(tc["function"], dict):
                name = tc["function"].get("name")
                arguments = tc["function"].get("arguments")
                if not isinstance(arguments, str):
                    arguments = _to_str_content(arguments)
            else:
                # nombre/args sueltos (args puede ser dict)
                name = tc.get("name")
                args = tc.get("args") or tc.get("arguments")
                arguments = args if isinstance(args, str) else _to_str_content(args)
            out.append({"id": tid, "name": name, "arguments": arguments})
        else:
            # objeto con atributos .id, .name, .args/.arguments
            tid = getattr(tc, "id", None)
            name = getattr(tc, "name", None)
            args = getattr(tc, "args", None) or getattr(tc, "arguments", None)
            arguments = args if isinstance(args, str) else _to_str_content(args)
            out.append({"id": tid, "name": name, "arguments": arguments})
    return out


# -------- serializer --------

def _serialize_message(msg: BaseMessage) -> Dict[str, Any]:
    """
    Dict estable: no es el esquema oficial de LC, pero es consistente
    para BD y rehidratación local.
    """
    base: Dict[str, Any] = {
        "type": msg.type,  # "human" | "ai" | "system" | "tool" | ...
        "content": msg.content,
        "name": getattr(msg, "name", None),
        "additional_kwargs": getattr(msg, "additional_kwargs", {}) or {},
    }

    if isinstance(msg, AIMessage):
        tcs = _norm_tool_calls(getattr(msg, "tool_calls", None))
        if tcs:
            base["tool_calls"] = tcs

    if isinstance(msg, ToolMessage):
        base["tool_call_id"] = getattr(msg, "tool_call_id", None)
        # garantizamos string
        base["content"] = _to_str_content(base["content"])

    return base


def _deserialize_message(d: Dict[str, Any]) -> BaseMessage:
    """
    Reconstruye mensajes a objetos LangChain.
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
        return ToolMessage(
            content=_to_str_content(content),
            tool_call_id=d.get("tool_call_id"),
            name=name,
            additional_kwargs=ak,
        )

    if mtype == "ai":
        tcs = _norm_tool_calls(d.get("tool_calls"))
        # AIMessage admite tool_calls como kw en versiones recientes de LC
        return AIMessage(content=content or "", tool_calls=tcs, additional_kwargs=ak)  # type: ignore[arg-type]

    # Fallback conservador
    return HumanMessage(content=_to_str_content(content), additional_kwargs=ak)


def _messages_to_wire(messages: List[BaseMessage]) -> List[Dict[str, Any]]:
#   return [_serialize_message(m) for m in messages]
    return messages_to_dict(messages)



def _messages_from_wire(items: List[Dict[str, Any]]) -> List[BaseMessage]:
 #  return [_deserialize_message(d) for d in items]
    return messages_from_dict(items)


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
    pending_info: Dict[str, Any]| None = None,
    lang: str | None = None,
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
        "pending_tool_calls": pending_tool_calls or [],
        "pending_info": pending_info or {},
        "lang": lang  ,   
    }   


def from_snapshot_dict(
    snap: Optional[Dict[str, Any]]
) -> Tuple[List[BaseMessage], Dict[str, Any], Dict[str, Any], Dict[str, Any], Dict[str, Any], Dict[str, Any], Dict[str, Any],list[Dict[str,Any]], Dict[str,Any], str|None]:
    """
    Reconstruye el estado vivo desde el dict que devuelve el CRUD.
    Devuelve: (messages, context, policy, flags, meta)
    """
    if not snap:
        return [], {}, {}, {}, {}, {}, {},[],{}, None
    messages = _messages_from_wire(snap.get("messages", []))
    context  = dict(snap.get("context", {}))
    policy   = dict(snap.get("policy",  {}))
    flags    = list(snap.get("flags",   []))
    meta     = dict(snap.get("meta",    {}))
    refs  = dict(snap.get("refs", {}))   
    memory   = dict(snap.get("memory",   {}))
    pending_tool_calls  = list(snap.get("pending_tool_calls",[]))
    pending_info = dict(snap.get("pending_info", {}))
    lang = snap.get("lang", "")
    return messages, context, policy, flags, meta, refs, memory, pending_tool_calls,pending_info,lang
 

from copy import deepcopy

PERSIST_BLACKLIST = {"runnable"}  # keys que NUNCA se persisten

def pack_persistent_state(state: dict) -> dict:
    """Devuelve el dict listo para JSON sin objetos runtime."""
    slim: Dict[str, Any] = {k: state.get(k) for k in state if k not in PERSIST_BLACKLIST}
   
    return slim

# def unpack_persistent_state(snap: dict, runtime_ctx: dict) -> dict:
#     """Reconstruye el state uniendo snapshot + runtime."""
#     state = deepcopy(snap) if snap else {}
#     state["runnable"] = runtime_ctx or {}
#     # return state