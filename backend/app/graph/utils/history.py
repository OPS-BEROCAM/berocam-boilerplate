from __future__ import annotations
from typing import List,Set
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage, BaseMessage
from app.utils.logger import logger
from app.crud import get_session_messages  # devuelve objetos con .is_user, .content

def load_history_from_db(db, session_id) -> List[BaseMessage]:
    """
    Convierte la tabla chatmessage en mensajes LangChain.
    Solo Human/AI: los ToolMessage antiguos NO se usan para nuevos turnos.
    """
    rows = get_session_messages(db, session_id)
    

    out: List[BaseMessage] = []
    for r in rows:
        out.append(HumanMessage(content=r.content) if r.is_user else AIMessage(content=r.content))
    return out

def inspect_messages(label: str, msgs):
    def _size(x):
        s = x if isinstance(x, str) else str(x)
        return len(s)
    total = 0
    logger.info(f"[HISTORY] \n=== {label} ===")
    for i, m in enumerate(msgs):
        c = m.content if hasattr(m, "content") else ""
        ak = getattr(m, "additional_kwargs", {})
        size_c = _size(c)
        size_ak = _size(ak)
        extra = []
        if isinstance(m, AIMessage) and getattr(m, "tool_calls", None):
            # ojo: tool_calls puede duplicar argumentos
            tc_size = _size(m.tool_calls)
            extra.append(f"tool_calls={tc_size}")
            total += tc_size
        logger.info(f"{i:02d} {m.__class__.__name__}: content={size_c} additional_kwargs={size_ak}" + (f" ({', '.join(extra)})" if extra else ""))
        total += size_c + size_ak
    logger.info(f"[HISTORY] TOTAL chars ≈ {total}\n")


# utils/history_clip.py
from typing import List
from langchain_core.messages import BaseMessage, AIMessage, HumanMessage, ToolMessage

from typing import Any, List, Optional, Tuple, Set


# ---------- Detectores robustos ----------

from typing import Any, List, Optional, Tuple, Set

# utils/messages_window.py  (o donde lo tengas)

# NOTA: evitamos genéricos parametrizados en anotaciones.
# Usamos solo tipos built-in sin subscript: list, set, dict, str, int, bool.
# No dependemos de clases de langchain en los type hints.

try:
    from langchain_core.messages import AIMessage, HumanMessage, ToolMessage  # type: ignore
except Exception:
    class AIMessage:  # type: ignore
        pass
    class HumanMessage:  # type: ignore
        pass
    class ToolMessage:  # type: ignore
        pass


# --------- helpers de rol / contenido / tools ---------

def _get_role(m):
    r = getattr(m, "role", None)
    if r:
        return str(r).lower()
    if isinstance(m, dict):
        r = m.get("role")
        if r:
            return str(r).lower()
    return None

def _get_content(m):
    c = getattr(m, "content", None)
    if c is None and isinstance(m, dict):
        c = m.get("content")
    return c

def _tool_calls_of(m):
    tcs = getattr(m, "tool_calls", None)
    if tcs:
        return list(tcs)
    if isinstance(m, dict):
        tcs = m.get("tool_calls")
        if tcs:
            return list(tcs)
    return []

def _is_tool_msg(m):
    if isinstance(m, ToolMessage):
        return True
    return _get_role(m) == "tool"

def _is_ai(m):
    if isinstance(m, AIMessage):
        return True
    return _get_role(m) in {"assistant", "ai"}

def _is_human(m):
    if isinstance(m, HumanMessage):
        return True
    return _get_role(m) in {"human", "user"}

def _is_system(m):
    return _get_role(m) == "system"


# --------- localizar último bloque de tools ---------

def _find_last_tools_block(messages):
    """
    Devuelve (start_idx, end_idx) del último bloque:
    - start_idx: índice del AI que trae tool_calls
    - end_idx: último ToolMessage contiguo después de ese AI
    Si no hay bloque, retorna None.
    """
    n = len(messages)
    for i in range(n - 1, -1, -1):
        m = messages[i]
        if _is_ai(m) and _tool_calls_of(m):
            end = i
            j = i + 1
            while j < n and _is_tool_msg(messages[j]):
                end = j
                j += 1
            return (i, end)
    return None


# --------- selector principal ---------

def last_n_keep_last_tools(messages, n):
    """
    - Conserva SOLO el último bloque de tools (AI con tool_calls + ToolMessages contiguos), si existe.
      *Ese bloque NO consume el cupo n*.
    - Añade además los últimos n mensajes de usuario/assistant SIN tool_calls.
    - Ignora system y ToolMessage fuera del último bloque.
    - Si NO hay bloque de tools, devuelve los últimos n user/assistant normales.
    - Mantiene el orden original.
    """
    if not messages or n <= 0:
        return []

    kept_idx = set()

    # 1) Bloque de tools (si existe)
    block = _find_last_tools_block(messages)
    if block:
        start, end = block
        for k in range(start, end + 1):
            kept_idx.add(k)

    # 2) Últimos n Human/Assistant normales (sin tool_calls)
    count = 0
    for i in range(len(messages) - 1, -1, -1):
        if i in kept_idx:
            continue
        m = messages[i]

        if _is_system(m):
            continue
        if _is_tool_msg(m):
            continue
        if _is_ai(m) and _tool_calls_of(m):
            continue  # AI con tool_calls (no es el del bloque) → fuera

        if (_is_human(m) or _is_ai(m)) and count < n:
            kept_idx.add(i)
            count += 1

    # 3) Salida ordenada
    return [messages[i] for i in range(len(messages)) if i in kept_idx]


# --------- debug opcional ---------

def debug_dump_selection(messages, kept_list):
    kept_ids = {id(x) for x in kept_list}

    def _lab(m):
        role = _get_role(m) or m.__class__.__name__
        tag = "TC" if (_is_ai(m) and _tool_calls_of(m)) else ""
        content = _get_content(m)
        if isinstance(content, str):
            preview = content
        else:
            preview = repr(content)
        if preview is None:
            preview = ""
        preview = preview.replace("\n", "\\n")
        if len(preview) > 120:
            preview = preview[:117] + "..."
        return f"{role.upper():>9} {tag:<2} | {preview}"

    orig = "\n".join(f"{i:04d}  {_lab(m)}" for i, m in enumerate(messages))
    kept_lines = "\n".join(
        f"{i:04d}  {_lab(m)}" for i, m in enumerate(messages) if id(m) in kept_ids
    )
    return f"--- ALL ---\n{orig}\n\n--- KEPT ---\n{kept_lines}\n"


# ---------- Detectores robustos ----------


# ---------- Debug opcional (muy útil) ----------


def last_n(messages: List[BaseMessage], n: int = 16) -> List[BaseMessage]:
    """Devuelve los últimos N mensajes relevantes para el diálogo, ignorando SystemMessages sintéticos."""
    filtered = [m for m in messages if not isinstance(m, SystemMessage)]
    return filtered[-n:]

from typing import List, Optional, Any, Dict
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage, ToolMessage, BaseMessage
import json

def _json_dumps_safe(o: Any) -> str:
    try:
        return json.dumps(o, ensure_ascii=False, separators=(",", ":"))
    except Exception:
        return "{}"

def _norm_text(s: Optional[str]) -> str:
    return (s or "").strip()

def _rolestrip(m: BaseMessage) -> Optional[str]:
    """Devuelve línea 'U:/A:/S:' con el content del mensaje o None si no se debe incluir."""
    if isinstance(m, ToolMessage):
        return None  # nunca transcript de tool
    if isinstance(m, AIMessage) and (m.tool_calls or []):
        return None  # no meter AI con tool_calls en transcript
    content = _norm_text(getattr(m, "content", ""))
    if not content:
        return None
    if isinstance(m, HumanMessage):
        return f"U: {content}"
    if isinstance(m, AIMessage):
        return f"A: {content}"
    if isinstance(m, SystemMessage):
        return f"S: {content}"
    return f"?: {content}"


def build_messages_for_llm(
    *,
    system_prompt: str,
    rolling_summary: str | None,
    history_msgs: List[BaseMessage],
    user_text: str,
) -> List[BaseMessage]:
    """
    Devuelve la ventana final para el LLM:
    [System] + [Resumen previo (opcional)] + [historial recortado] + [Human actual]
    """
     
    msgs: List[BaseMessage] = [SystemMessage(content=system_prompt)]
    if rolling_summary:
        msgs.append(SystemMessage(content=f"[Resumen previo]\n{rolling_summary.strip()}"))

    msgs.extend(history_msgs)

    if user_text:
        msgs.append(HumanMessage(content=user_text))
    
    #res = count_tokens_for_messages(msgs, model="gpt-4o-mini")
    #logger.info(res["total"])
    #for row in res["by_message"]:
    #    logger.info(row)

    logger.info("MENSAJES QUE VE EL LLM\n %s",msgs,extra={"pretty":True,"topic":"llm_messages_full"})
    return msgs


from typing import List, Optional
from langchain_core.messages import BaseMessage, SystemMessage, HumanMessage, AIMessage

def _ai_content_only(ai: AIMessage) -> AIMessage:
    """
    Devuelve un AIMessage con SOLO 'content'.
    - Sin tool_calls
    - Sin additional_kwargs
    - Conserva el id si lo tuviera (opcional)
    """
    return AIMessage(
        content=ai.content,
        id=getattr(ai, "id", None),
        additional_kwargs={},   # limpiamos kwargs
        # no pasamos tool_calls
    )

def _sanitize_history_ai_except_last(history_msgs: List[BaseMessage]) -> List[BaseMessage]:
    """
    Copia el historial:
      - Todos los AI anteriores al último → content-only
      - Último AI → intacto
      - Human/Tool/System → sin cambios
      - Orden original preservado
    """
    if not history_msgs:
        return []

    # localizar índice del último AI
    last_ai_idx: Optional[int] = None
    for i in range(len(history_msgs) - 1, -1, -1):
        if isinstance(history_msgs[i], AIMessage):
            last_ai_idx = i
            break

    sanitized: List[BaseMessage] = []
    for i, m in enumerate(history_msgs):
        if isinstance(m, AIMessage) and last_ai_idx is not None and i != last_ai_idx:
            sanitized.append(_ai_content_only(m))
        else:
            sanitized.append(m)
    return sanitized

def build_messages_for_llm_compact(
    *,
    system_preamble: str,
    rolling_summary: Optional[str],
    history_msgs: List[BaseMessage],
    user_text: Optional[str],
) -> List[BaseMessage]:
    """
    Mismo contrato que build_messages_for_llm:
      [System] + [SUMMARY opcional] + [HISTORY] + [Human actual]
    Única diferencia: AI previos al último → content-only.
    """
    msgs: List[BaseMessage] = []

    # System
    if system_preamble:
        msgs.append(SystemMessage(content=system_preamble.strip()))

    # SUMMARY opcional (igual que tu build_messages_for_llm)
    if rolling_summary:
        msgs.append(SystemMessage(content=f"[Resumen previo]\n{rolling_summary.strip()}"))

    # Historial saneado (solo cambiamos AI anteriores al último)
    msgs.extend(_sanitize_history_ai_except_last(history_msgs))

    # Human actual
    if user_text:
        msgs.append(HumanMessage(content=user_text))

    return msgs


# pip install tiktoken

import json
from typing import Any, Dict, List, Tuple
import tiktoken

# --- Reglas aproximadas por modelo (basadas en cookbook). Fallback genérico si no coincide.
# tokens_per_message, tokens_per_name
CHAT_RULES = {
    # familias modernas
    "gpt-4o": (3, 1),
    "gpt-4o-mini": (3, 1),
    "gpt-4.1": (3, 1),
    "gpt-4.1-mini": (3, 1),
    # turbo clásicas
    "gpt-4-0613": (3, 1),
    "gpt-3.5-turbo-0613": (3, 1),
    "gpt-3.5-turbo-0301": (4, -1),
}

def _encoding_for_model(model: str):
    try:
        return tiktoken.encoding_for_model(model)
    except Exception:
        # Modelos no mapeados → usa cl100k_base (cubre GPT-3.5/4* y 4o)
        return tiktoken.get_encoding("cl100k_base")

def _chat_rules_for_model(model: str) -> Tuple[int, int]:
    # Busca coincidencia exacta o por prefijo
    if model in CHAT_RULES:
        return CHAT_RULES[model]
    for k in CHAT_RULES:
        if model.startswith(k):
            return CHAT_RULES[k]
    # Fallback razonable
    return (3, 1)

def _count_text(enc, text: str) -> int:
    if not text:
        return 0
    return len(enc.encode(text))

def _count_content_field(enc, content: Any) -> int:
    """
    content puede ser:
      - str
      - lista de partes multimodales [{type: 'text'|'image_url'|..., ...}]
    Contamos solo el texto (las imágenes no son tokens de texto).
    """
    if content is None:
        return 0
    if isinstance(content, str):
        return _count_text(enc, content)
    if isinstance(content, list):
        total = 0
        for part in content:
            if isinstance(part, dict) and part.get("type") == "text":
                total += _count_text(enc, part.get("text", ""))
        return total
    # Otros tipos (p.ej. dict) → cuenta el JSON como texto
    try:
        return _count_text(enc, json.dumps(content, ensure_ascii=False))
    except Exception:
        return _count_text(enc, str(content))

def _count_tool_calls(enc, tool_calls: Any) -> int:
    """
    Cuenta tokens de tool_calls en mensajes del assistant:
    [{"type":"function","function":{"name":"...","arguments":"{...}"}}]
    """
    if not tool_calls:
        return 0
    total = 0
    for tc in tool_calls:
        if not isinstance(tc, dict):
            total += _count_text(enc, str(tc))
            continue
        fn = tc.get("function", {})
        total += _count_text(enc, fn.get("name", ""))
        # arguments suele venir como string JSON
        args = fn.get("arguments")
        if isinstance(args, str):
            total += _count_text(enc, args)
        else:
            try:
                total += _count_text(enc, json.dumps(args, ensure_ascii=False))
            except Exception:
                total += _count_text(enc, str(args))
    return total


def message_to_dict(m: Any) -> Dict[str, Any]:
    """Normaliza cualquier mensaje (dict o BaseMessage) a dict estándar."""
    if isinstance(m, dict):
        return m

    if isinstance(m, SystemMessage):
        return {"role": "system", "content": m.content}
    if isinstance(m, HumanMessage):
        return {"role": "user", "content": m.content}
    if isinstance(m, AIMessage):
        d = {"role": "assistant", "content": m.content}
        if getattr(m, "tool_calls", None):
            d["tool_calls"] = m.tool_calls
        if getattr(m, "name", None):
            d["name"] = m.name
        return d
    if isinstance(m, ToolMessage):
        return {
            "role": "tool",
            "content": m.content,
            "tool_call_id": getattr(m, "tool_call_id", None)
        }

    # fallback
    return {
        "role": getattr(m, "role", "user"),
        "content": getattr(m, "content", str(m))
    }

def count_tokens_for_messages(
    messages1: List[Dict[str, Any]],
    model: str = "gpt-4o-mini",
) -> Dict[str, Any]:
    """
    Devuelve:
      {
        "total": int,
        "by_message": [
           {"index": i, "role": "...", "tokens": n, "notes": "..."},
           ...
        ],
        "rules": {"tokens_per_message": x, "tokens_per_name": y},
        "reply_primer_tokens": 3
      }
    """

    messages = [message_to_dict(m) for m in messages1]

    enc = _encoding_for_model(model)
    tokens_per_message, tokens_per_name = _chat_rules_for_model(model)

    total = 0
    breakdown = []

    for i, m in enumerate(messages):
        role = m.get("role", "")
        name = m.get("name")
        content = m.get("content")
        tool_calls = m.get("tool_calls")

        # Base por mensaje (marcado de chat interno del modelo)
        msg_tokens = tokens_per_message

        # role
        msg_tokens += _count_text(enc, role)

        # name (si procede)
        if name:
            msg_tokens += tokens_per_name
            msg_tokens += _count_text(enc, name)

        # content
        msg_tokens += _count_content_field(enc, content)

        # Si es assistant con tool_calls
        if tool_calls and role == "assistant":
            msg_tokens += _count_tool_calls(enc, tool_calls)

        # Mensajes de rol "tool" (respuesta de la tool): su contenido cuenta como texto normal
        if role == "tool":
            # ya contamos content arriba; aquí no añadimos extra
            pass

        breakdown.append({
            "index": i,
            "role": role,
            "tokens": msg_tokens,
            "notes": ("includes tool_calls" if tool_calls else "")
        })
        total += msg_tokens

    # El modelo añade ~3 tokens para el priming de la respuesta
    reply_primer = 3
    total += reply_primer

    return {
        "total": total,
        "by_message": breakdown,
        "rules": {
            "tokens_per_message": tokens_per_message,
            "tokens_per_name": tokens_per_name
        },
        "reply_primer_tokens": reply_primer,
        "model_used": model,
    }
