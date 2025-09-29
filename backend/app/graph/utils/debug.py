# app/graph/utils/debug.py
from __future__ import annotations
import json, logging
from typing import List, Optional
from langchain_core.messages import BaseMessage


def _safe_json(o):
    try:
        return json.dumps(o, ensure_ascii=False)
    except Exception:
        return str(o)

def _role(m: BaseMessage) -> str:
    return getattr(m, "type", m.__class__.__name__)

def _tag(m: BaseMessage) -> str:
    return (getattr(m, "additional_kwargs", {}) or {}).get("ctx_tag") or ""

def _to_str(content) -> str:
    if isinstance(content, (dict, list)):
        try:
            return json.dumps(content, ensure_ascii=False)
        except Exception:
            return str(content)
    return str(content or "")

def _truncate(s: str, limit: int) -> str:
    return s if len(s) <= limit else s[:limit] + "…"

def format_tail_messages(msgs: List[BaseMessage], n: int = 2, per_msg_limit: int = 800) -> str:
    """
    Devuelve un string con los últimos 'n' mensajes formateados.
    Útil para logs o para persistir un snapshot de depuración.
    """
    if not msgs:
        return "(sin mensajes)"
    tail = msgs[-n:]
    lines = []
    base_idx = len(msgs) - len(tail)
    for i, m in enumerate(tail):
        role = _role(m)
        tag = _tag(m)
        content = _truncate(_to_str(getattr(m, "content", "")), per_msg_limit)
        tcalls = getattr(m, "tool_calls", None)
        header = f"[{base_idx + i:02d}] {role}{'['+tag+']' if tag else ''}"
        if tcalls:
            # vista breve de tool_calls (id, name)
            try:
                preview = [{"id": tc.get("id"), "name": tc.get("name")} for tc in tcalls]  # type: ignore[attr-defined]
            except Exception:
                preview = str(tcalls)
            content += f"\n<<tool_calls>> {preview}"
        lines.append(f"{header}\n{content}")
    return "\n\n".join(lines)

def log_tail_messages(logger: logging.Logger, msgs: List[BaseMessage], n: int = 2, level: int = logging.DEBUG) -> None:
    """
    Escribe en el logger los últimos 'n' mensajes con formato legible.
    """
    logger.log(level, "\n" + format_tail_messages(msgs, n=n)
               
)


def _msg_role(m: BaseMessage) -> str:
    # LangChain usa .type = "system" | "human" | "ai" | "tool"
    return getattr(m, "type", m.__class__.__name__)

def _msg_tag(m: BaseMessage) -> str:
    return (getattr(m, "additional_kwargs", {}) or {}).get("ctx_tag") or ""

def _truncate(s: str, limit: int) -> str:
    return s if len(s) <= limit else s[:limit] + "…"

def debug_dump_messages(msgs: List[BaseMessage], log: logging.Logger, *, per_msg_limit: int = 3000, total_limit: int = 20000,level: int = logging.DEBUG) -> None:
    """
    Imprime el prompt completo que se envía al LLM (roles, tags, contenidos y tool_calls).
    Aplica truncado para no reventar logs.
    """
    lines = []
    total = 0
    for i, m in enumerate(msgs):
        role = _msg_role(m)
        tag = _msg_tag(m)
        header = f"[{i:02d}][{role}]{'['+tag+']' if tag else ''}"
        content = m.content
        # Normaliza contenido
        if isinstance(content, (dict, list)):
            content_str = _safe_json(content)
        else:
            content_str = str(content or "")
        # Adjunta tool_calls si existen (AIMessage)
        tcalls = getattr(m, "tool_calls", None)
        if tcalls:
            content_str += "\n<<tool_calls>>\n" + _safe_json(tcalls) + "\n<</tool_calls>>"
        chunk = header + "\n" + _truncate(content_str, per_msg_limit)
        total += len(chunk)
        lines.append(chunk)
        if total >= total_limit:
            lines.append(f"\n…[truncado, límite total {total_limit} chars]…")
            break
    log.log(level,"\n" + "\n\n".join(lines))