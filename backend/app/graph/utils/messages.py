import re
from typing import Optional, Dict, Tuple, Any, List
from langchain_core.messages import AIMessage
from langchain_core.messages import (
    BaseMessage,
    messages_to_dict,
    messages_from_dict,
)

# Prefijo para mensajes internos (no mostrar al usuario/monitor)
LLM_TOOL_CALL_PREFIX = "[LLM_TOOL_CALL]"

# ---------------------------------------------------------
# WHY parser: INTENT=crear | OBJECT=orden | REASON=... | STAGE=collecting
# ---------------------------------------------------------

# Patrón genérico KEY=VAL para las 4 claves del WHY (INTENT, OBJECT, REASON, STAGE).
_WHY_KV_RE = re.compile(r"\s*([A-Z]+)\s*=\s*(.*?)\s*$")
_WHY_BLOCK_RE = re.compile(r"\[why\](.*?)\[/\]", flags=re.DOTALL | re.IGNORECASE)


def parse_why_string(why: str) -> Optional[Dict[str, str]]:
    """
    Parsea una cadena WHY del estilo:
        "INTENT=crear | OBJECT=orden | REASON=xxx | STAGE=collecting"

    Devuelve un dict con:
        {
          "intent": "...",
          "object": "...",
          "reason": "...",
          "stage": "..."
        }

    → Si falta INTENT u OBJECT, se considera inválido y devuelve None.
    """
    if not why:
        return None

    # Limpia marcadores tipo [why] ... [/why] o [/]
    cleaned = re.sub(r"\[(?:/)?why\]", "", why, flags=re.IGNORECASE)
    cleaned = re.sub(r"\[/\]", "", cleaned, flags=re.IGNORECASE)

    # Separa por "|" y limpia espacios.
    parts = [p.strip() for p in cleaned.strip().split("|") if p.strip()]
    if not parts:
        return None

    out: Dict[str, str] = {}
    for part in parts:
        m = _WHY_KV_RE.match(part)
        if not m:
            continue

        key = m.group(1).upper().strip()
        val = m.group(2).strip()

        # Estandarizamos las claves del WHY.
        if key == "INTENT":
            out["intent"] = val
        elif key == "OBJECT":
            out["object"] = val
        elif key == "REASON":
            out["reason"] = val
        elif key == "STAGE":
            out["stage"] = val
        elif key == "DECISION":
            out["decision"] = val

    # Un WHY sin intent u object no sirve para guiar el flujo.
    if "intent" not in out or "object" not in out:
        return None

    # Aseguramos valores por defecto.
    out.setdefault("reason", "")
    out.setdefault("stage", "collecting")
    return out


def strip_why_from_text(text: Optional[str]) -> str:
    """
    Quita cualquier bloque/linea WHY del texto para mostrarlo al usuario.
    - Elimina bloques [why] ... [/]
    - Elimina primera línea si es un WHY válido (INTENT=... | OBJECT=...)
    """
    if text is None:
        return ""
    s = str(text)
    if not s:
        return ""
    # Elimina bloques [why] ... [/]
    s = _WHY_BLOCK_RE.sub("", s)
    # Elimina cierres sueltos [/]
    s = re.sub(r"\[/\]", "", s, flags=re.IGNORECASE)
    # Elimina línea WHY en formato "INTENT=... | OBJECT=..."
    s, _ = _extract_why_from_content(s)
    return s.strip()

def is_llm_tool_call_text(text: Optional[str]) -> bool:
    if text is None:
        return False
    s = str(text).lstrip()
    return s.startswith(LLM_TOOL_CALL_PREFIX)


# ---------------------------------------------------------
# WHY desde content (primera línea del mensaje)
# ---------------------------------------------------------

def _extract_why_from_content(content: str) -> Tuple[str, Optional[Dict[str, str]]]:
    """
    Si el LLM ha colocado el WHY como primera línea del texto:

        "INTENT=... | OBJECT=... | ...\n
         resto del contenido"

    → Extrae esa línea, la parsea con parse_why_string()
    → Devuelve (content_sin_esa_línea, why_dict)
    """
    if not content:
        return content, None

    # Caso 1: WHY en bloque inline (p. ej. "[why]...[/] Hola ...").
    # Debemos quitar solo el bloque WHY y conservar el resto del texto.
    block_match = _WHY_BLOCK_RE.search(content)
    if block_match:
        block_inner = block_match.group(1) or ""
        maybe = parse_why_string(block_inner)
        if maybe:
            clean = (content[: block_match.start()] + content[block_match.end() :]).strip()
            return clean, maybe

    # Caso 2: WHY en primera línea sin marcadores de bloque.
    lines = content.splitlines()

    # Buscamos la primera línea no vacía.
    idx = None
    for i, line in enumerate(lines):
        if line.strip():
            idx = i
            break

    if idx is None:
        return content, None

    first = lines[idx].strip()
    maybe = parse_why_string(first)
    if not maybe:
        return content, None

    # Eliminamos la línea del WHY y cualquier whitespace sobrante.
    new_lines = lines[:idx] + lines[idx + 1 :]
    while new_lines and not new_lines[0].strip():
        new_lines.pop(0)

    clean = "\n".join(new_lines)
    return clean, maybe


# ---------------------------------------------------------
# Reconstruir WHY string desde dict
# ---------------------------------------------------------
def build_why_string(why: Optional[Dict[str, str]]) -> str:
    """
    Reconstruye la cadena WHY en el formato:
      INTENT=<...> | OBJECT=<...> | REASON=<...> | STAGE=<...> | DECISION=<...>

    - Orden fijo: INTENT, OBJECT, REASON, STAGE, DECISION.
    - Omite claves ausentes/vacías; INTENT y OBJECT son obligatorias para que tenga sentido.
    - Devuelve cadena vacía si no hay intent u object.
    """
    if not why:
        return ""
    intent = (why.get("intent") or "").strip()
    obj = (why.get("object") or "").strip()
    if not intent or not obj:
        return ""
    reason = (why.get("reason") or "").strip()
    stage = (why.get("stage") or "").strip()
    decision = (why.get("decision") or "").strip()

    parts = [
        f"INTENT={intent}",
        f"OBJECT={obj}",
    ]
    if reason:
        parts.append(f"REASON={reason}")
    if stage:
        parts.append(f"STAGE={stage}")
    if decision:
        parts.append(f"DECISION={decision}")

    return " | ".join(parts)


# ---------------------------------------------------------
# WHY desde tool_calls (cualquier tool con args["why"])
# ---------------------------------------------------------

def _extract_why_from_tool_calls(tool_calls: List[Any]) -> Optional[Dict[str, str]]:
    """
    Recorre los tool_calls buscando un args["why"] válido.
    Esta vía tiene prioridad absoluta sobre WHY en el content.

    → El primer WHY válido encontrado en tool_calls se devuelve.
    """
    if not tool_calls:
        return None

    for tc in tool_calls:
        # tc puede ser un ToolCall o un dict.
        name = getattr(tc, "name", None) or tc.get("name") if isinstance(tc, dict) else None

        args = getattr(tc, "args", None)
        if args is None and isinstance(tc, dict):
            args = tc.get("args")
        args = args or {}

        why_raw = args.get("why")
        if not why_raw:
            continue

        maybe = parse_why_string(why_raw)
        if maybe:
            return maybe

    return None


# ---------------------------------------------------------
# Simplificar tool_calls de LangGraph -> [{"name","args"}]
# ---------------------------------------------------------

def _simplify_tool_calls(tool_calls: List[Any]) -> List[Dict[str, Any]]:
    """
    Normaliza tool_calls de LangGraph/LC a una lista de dicts simples:
        [{"name": <str>, "args": <dict>}]

    Esto facilita el procesamiento posterior (strip, safe_tools, pick, etc.).
    """
    simple: List[Dict[str, Any]] = []

    for tc in tool_calls:
        name = getattr(tc, "name", None) or (tc.get("name") if isinstance(tc, dict) else None)

        args = getattr(tc, "args", None)
        if args is None and isinstance(tc, dict):
            args = tc.get("args")
        args = args or {}

        simple.append({"name": name, "args": dict(args)})

    return simple


# ---------------------------------------------------------
# Función principal para AIMessage de LangGraph
# ---------------------------------------------------------

def normalize_ai_message(
    ai_msg: AIMessage,
) -> Tuple[AIMessage, Optional[Dict[str, str]], Optional[str], Dict[str, Any], Optional[str]]:
    """
    Normaliza un AIMessage usando los criterios de tu runtime:

    - Extrae el WHY (preferencia: tool_calls → content).
    - Devuelve el WHY en texto (si existe) además del dict.
    - NO toca ni elimina los tool_calls del mensaje.
    - Limpia SIEMPRE el content de bloques WHY.
    - Devuelve también un dict chat-style para persistencia/UI.

    Retorna:
        clean_ai_msg:  mensaje AI con content limpio de WHY y tool_calls intactos
        why:           dict con intent/object/reason/stage, o None
        why_text:      WHY en texto plano (formato [why]...[/] o interior), o None
        clean_msg_dict dict {"role": "assistant", "content": "..."}
        lang:          código LANG extraído de REASON (o None)
    """
    if not isinstance(ai_msg, AIMessage):
        raise TypeError(
            f"normalize_ai_message espera AIMessage, recibió {type(ai_msg)}"
        )

    # -- 1) Pasamos el mensaje LC a dict para manipular internals --
    raw = messages_to_dict([ai_msg])[0]  # {"type": "ai", "data": {...}}
    data = raw.get("data") or {}

    # -- 2) Content → string uniforme --
    raw_content = data.get("content")
    if isinstance(raw_content, list):
        parts = []
        for part in raw_content:
            if isinstance(part, dict) and "text" in part:
                parts.append(part["text"])
            else:
                parts.append(str(part))
        raw_content_str = "\n".join(parts)
    elif raw_content is None:
        raw_content_str = ""
    else:
        raw_content_str = str(raw_content)

    # -- 3) Tool calls originales (NO se modifican) --
    raw_tools = data.get("tool_calls") or []

    # 3.a) Intentamos WHY desde las tool_calls primero
    why = _extract_why_from_tool_calls(raw_tools)
    why_text: Optional[str] = None

    # -- 4) SIEMPRE limpiamos el content de WHY --
    clean_content_str, why_from_content = _extract_why_from_content(raw_content_str)
    # Solo usamos el WHY del content si no lo habíamos encontrado ya en tools
    if why is None and why_from_content:
        why = why_from_content
    lang: Optional[str] = None
    if why is not None:
        reason = (why.get("reason") or "").strip()
        if "LANG=" not in reason:
            why["reason"] = f"{reason} LANG=und".strip()
            reason = why["reason"]
        m = re.search(r"(?:^|\\s)LANG=([A-Za-z0-9_-]+)", reason)
        if m:
            lang = m.group(1)
    if why is not None:
        # Reconstruye un texto canónico a partir del dict (o el bruto si ya venía de content)
        if why_from_content:
            why_text = why_from_content.get("raw") if isinstance(why_from_content, dict) else None
        if not why_text:
            # Ensambla texto tipo "INTENT=... | OBJECT=... | REASON=... | STAGE=..."
            parts = []
            for key in ("INTENT", "OBJECT", "REASON", "STAGE", "DECISION"):
                val = why.get(key) or why.get(key.lower()) if isinstance(why, dict) else None
                if val:
                    parts.append(f"{key}={val}")
            if parts:
                why_text = " | ".join(parts)

    # ❗ No se eliminan ni alteran los tool_calls:
    # nada de data.pop("tool_calls", None)
    # ni cambios en additional_kwargs.

    # -- 6) Actualizamos solo el content limpio --
    data["content"] = clean_content_str
    raw["data"] = data

    # Mensaje limpio para seguir en el grafo (content limpio + tool_calls intactos)
    clean_ai_msg: AIMessage = messages_from_dict([raw])[0]  # type: ignore[assignment]

    # -- 7) Formato minimalista para persistencia/UI --
    clean_msg_dict: Dict[str, Any] = {"role": "assistant"}
    if clean_content_str:
        clean_msg_dict["content"] = clean_content_str

    return clean_ai_msg, why, why_text, clean_msg_dict, lang



# --------------------------------------------------------------------
# Tipos y helpers para clean_messages_for_persist
# --------------------------------------------------------------------

TOOL_MESSAGE_TYPES = {"tool", "tool_message", "tool_result"}
AI_MESSAGE_TYPES = {"ai", "assistant"}


def _has_nonempty_content_data(data: dict) -> bool:
    """
    Determina si un mensaje LC tiene contenido "legible" (texto no vacío).
    Sirve para evitar guardar mensajes vacíos con sólo tool_calls.
    """
    content = data.get("content", None)

    if content is None:
        return False

    if isinstance(content, str):
        return content.strip() != ""

    if isinstance(content, list):
        for ch in content:
            # Casos texto plano
            if isinstance(ch, str) and ch.strip():
                return True

            # Casos dict con contenido
            if isinstance(ch, dict):
                text = ch.get("text")
                if isinstance(text, str) and text.strip():
                    return True
                if ch.get("content"):
                    return True
        return False

    # Contenidos raros → consideramos que es “algo”.
    return True


def _get_tool_calls_data(data: dict) -> Any:
    """
    Extrae los tool_calls de data o de additional_kwargs.
    Esto homogeniza diferencias entre LC/LangGraph.
    """
    if data.get("tool_calls"):
        return data["tool_calls"]

    add = data.get("additional_kwargs") or {}
    return add.get("tool_calls")


def _clear_tool_calls_in_data(data: dict) -> None:
    """
    Elimina tool_calls de data y de additional_kwargs para persistencia.
    """
    data.pop("tool_calls", None)

    add = data.get("additional_kwargs")
    if isinstance(add, dict) and "tool_calls" in add:
        new_add = dict(add)
        new_add.pop("tool_calls", None)
        data["additional_kwargs"] = new_add


def clean_messages_for_persist(messages: List[BaseMessage]) -> List[BaseMessage]:
    """
    Prepara un histórico "limpio" para persistir:

    - Se eliminan mensajes tool/tool_result/tool_message (no son útiles para histórico).
    - Para mensajes AI:
        * si sólo tienen tool_calls y no contenido → se descartan
        * si tienen contenido y tool_calls → se conserva el contenido y se borran tool_calls

    Devuelve una lista de BaseMessage reconstruida desde dicts.
    """
    raw_list = messages_to_dict(messages)
    cleaned_dicts = []

    for msg in raw_list:
        m_type = msg.get("type")
        data = msg.get("data") or {}

        # Eliminamos mensajes puramente de tools.
        if m_type in TOOL_MESSAGE_TYPES:
            continue

        if m_type in AI_MESSAGE_TYPES:
            has_tool_calls = bool(_get_tool_calls_data(data))
            has_content = _has_nonempty_content_data(data)

            # AI sin contenido y con tool_calls → no se guarda.
            if has_tool_calls and not has_content:
                continue

            # AI con contenido y tool_calls → limpiamos los tool_calls.
            if has_tool_calls and has_content:
                _clear_tool_calls_in_data(data)

            msg["data"] = data

        cleaned_dicts.append(msg)

    return messages_from_dict(cleaned_dicts)
