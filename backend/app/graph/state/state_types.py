from __future__ import annotations
from typing import (
    TypedDict,
    Annotated,
    Optional,
    Dict,
    Any,
    List,
    Set,
    Tuple,
    Iterable,
)
from uuid import UUID
from langchain_core.messages import BaseMessage, AIMessage, ToolMessage, SystemMessage
from langgraph.graph.message import add_messages  # puede seguir usándose en otros sitios

from .pending_info_helpers import PendingInfo  # 👈 importa tu tipo

# ============================
# Configuración y utilidades
# ============================

# Clave/valor de señal para activar el strip al FINAL del turno de tools
STRIP_SIGNAL_KEY = "strip_now"
STRIP_SIGNAL_VAL = True

# Nueva señal: limpiar solo histórico previo y luego añadir el batch tal cual
CLEAN_AND_ADD_KEY = "clean_and_add"
CLEAN_AND_ADD_VAL = True

# Rutas cuya rama debe REEMPLAZARSE por completo (no deep-merge)
DEFAULT_REPLACE_PATHS: Set[Tuple[str, ...]] = {
    # OJO: cada ruta es una tupla distinta (ver comentario más abajo)
    ("address_ctx",),
    ("user_ctx",),
    ("order_ctx",),
    ("account_ctx",),
    # añade aquí otras vistas volátiles si quieres:
    # ("views", "orders"),
    # ("views", "accounts"),
}

# Rutas de meta que deben REEMPLAZARSE por completo (evita arrastre entre turnos)
DEFAULT_META_REPLACE_PATHS: Set[Tuple[str, ...]] = {
    ("last_tool",),
    ("llm_last_tool",),
    ("llm_tool_calls",),
}


def deep_merge(a: Dict[str, Any], b: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(a)
    for k, v in b.items():
        if k in out and isinstance(out[k], dict) and isinstance(v, dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def merge_meta(
    old: Optional[Dict[str, Any]],
    new: Optional[Dict[str, Any]],
    *,
    replace_paths: Iterable[Tuple[str, ...]] = DEFAULT_META_REPLACE_PATHS,
    _path: Tuple[str, ...] = (),
) -> Dict[str, Any]:
    """
    Deep-merge con REEMPLAZO TOTAL para ciertas rutas de meta.
    Evita que last_tool/llm_last_tool arrastren campos antiguos.
    """
    if not new:
        return dict(old or {})

    res: Dict[str, Any] = dict(old or {})
    replace_set = set(replace_paths)

    for k, v in new.items():
        path = _path + (k,)
        if path in replace_set:
            res[k] = v
            continue

        ov = res.get(k)
        if isinstance(ov, dict) and isinstance(v, dict):
            res[k] = merge_meta(ov, v, replace_paths=replace_set, _path=path)
        else:
            res[k] = v
    return res


# =========================================
# --- reducers auxiliares para messages ---
# =========================================

def _content_get_text(content: object) -> str:
    """Extrae texto humano de un content (str o lista de segmentos {type:'text'})."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: List[str] = []
        for seg in content:
            if isinstance(seg, dict) and seg.get("type") == "text":
                t = seg.get("text", "")
                if isinstance(t, str) and t.strip():
                    parts.append(t)
        return "\n".join(parts)
    return str(content or "")


def _clean_ai(ai: AIMessage) -> AIMessage:
    """
    Limpia un AIMessage:
      - Elimina tool_calls y additional_kwargs extraños.
      - Conserva el texto si lo hay; si no, deja content="" (para alternancia).
    """
    txt = _content_get_text(ai.content).strip()
    return AIMessage(
        content=txt,  # puede ser ""
        id=getattr(ai, "id", None),
        response_metadata=getattr(ai, "response_metadata", None),
        additional_kwargs={},  # sin tool_calls ni extras
    )


def _is_strip_signal(msg: BaseMessage) -> bool:
    """Detecta la señal de strip en un SystemMessage del batch NUEVO."""
    if not isinstance(msg, SystemMessage):
        return False
    kw = getattr(msg, "additional_kwargs", {}) or {}
    return kw.get(STRIP_SIGNAL_KEY) is STRIP_SIGNAL_VAL


def _is_clean_and_add_signal(msg: BaseMessage) -> bool:
    """Detecta la señal clean_and_add en un SystemMessage del batch NUEVO."""
    if not isinstance(msg, SystemMessage):
        return False
    kw = getattr(msg, "additional_kwargs", {}) or {}
    return kw.get(CLEAN_AND_ADD_KEY) is CLEAN_AND_ADD_VAL


def strip_on_signal_and_add(
    old: Optional[List[BaseMessage]],
    new: Optional[Iterable[BaseMessage]],
    *,
    drop_empty_ai: bool = True,
) -> List[BaseMessage]:
    """
    Reducer gobernado por dos señales:

    Parámetro:
        drop_empty_ai (bool): si True (por defecto), elimina AIMessage
        que queden sin texto tras limpiar tool_calls.

    1) strip_now:
       - Concatena old+new.
       - Si en 'new' hay SystemMessage con additional_kwargs[strip_now]=True:
           · Limpia TODO prev+batch:
               - elimina ToolMessage,
               - limpia AIMessage (quita tool_calls; si vacío y drop_empty_ai=True → descartar),
               - elimina la propia señal.

    2) clean_and_add:
       - Limpia SOLO old:
           - elimina ToolMessage,
           - limpia AIMessage (si vacío y drop_empty_ai=True → descartar)
       - Añade batch tal cual, excepto la señal.

    3) Sin señales → append normal.
    """

    prev = list(old or [])
    batch = list(new or [])

    # Utilidad interna para decidir si un AIMessage se queda fuera
    def _maybe_add_ai(clean_ai_msg: AIMessage, out_list: List[BaseMessage]):
        if not drop_empty_ai:
            out_list.append(clean_ai_msg)
            return
        text = getattr(clean_ai_msg, "content", "")
        if isinstance(text, str) and not text.strip():
            return  # lo descartamos
        out_list.append(clean_ai_msg)

    # ===========================================
    # 1) strip_now → limpiar TODO prev + batch
    # ===========================================
    if any(_is_strip_signal(m) for m in batch):
        out = prev + batch
        cleaned: List[BaseMessage] = []

        for m in out:
            if _is_strip_signal(m):
                continue
            if isinstance(m, ToolMessage):
                continue
            if isinstance(m, AIMessage):
                ai_clean = _clean_ai(m)
                _maybe_add_ai(ai_clean, cleaned)
                continue
            cleaned.append(m)

        return cleaned

    # ===========================================
    # 2) clean_and_add → limpiar solo prev
    # ===========================================
    if any(_is_clean_and_add_signal(m) for m in batch):
        cleaned_prev: List[BaseMessage] = []

        # limpiar SOLO el histórico previo
        for m in prev:
            # 1) siempre eliminamos ToolMessage
            if isinstance(m, ToolMessage):
                continue
            # 2) limpiamos AIMessage (quitando tool_calls)
            if isinstance(m, AIMessage):
                ai_clean = _clean_ai(m)
                _maybe_add_ai(ai_clean, cleaned_prev)
                continue
            # 3) opcional: eliminar antiguos supervisores de tools
            if isinstance(m, SystemMessage):
                content = getattr(m, "content", "") or ""
                if isinstance(content, str) and "[SUPERVISOR_TOOLS]" in content:
                    # este supervisor viejo ya no nos sirve: lo omitimos
                    continue
            
            # 4) el resto de mensajes se conservan
            cleaned_prev.append(m)

        # batch sin la señal
        cleaned_batch: List[BaseMessage] = []
        for m in batch:
            if _is_clean_and_add_signal(m):
                continue
            cleaned_batch.append(m)

        return cleaned_prev + cleaned_batch

    # ===========================================
    # 3) Sin señales → append normal
    # ===========================================
    return prev + batch


# ==================================
# --- reducers para otros campos ---
# ==================================

def replace_flags(
    _old: Optional[List[str]],
    new: Optional[List[str]],
) -> List[str]:
    """Sobrescribe por completo las flags si el nodo devuelve nuevas."""
    return list(new or [])


def merge_refs(
    old: Optional[Dict[str, Any]],
    new: Optional[Dict[str, Any]],
    *,
    replace_paths: Iterable[Tuple[str, ...]] = DEFAULT_REPLACE_PATHS,
    _path: Tuple[str, ...] = (),
) -> Dict[str, Any]:
    """
    Deep-merge con REEMPLAZO TOTAL para ciertas rutas (por ejemplo address_ctx).
    - Si path ∈ replace_paths -> res[path] = new[path] (sustitución completa).
    - Si ambos valores son dict -> merge recursivo.
    - En el resto de casos -> new sobreescribe old.
    """
    if not new:
        return dict(old or {})

    res: Dict[str, Any] = dict(old or {})
    ops = new.get("__refs_ops__") if isinstance(new, dict) else None
    if isinstance(ops, dict):
        for path in ops.get("delete", []) or []:
            if not isinstance(path, (list, tuple)) or not path:
                continue
            cur = res
            for key in path[:-1]:
                if not isinstance(cur, dict) or key not in cur:
                    cur = None
                    break
                cur = cur.get(key)
            if isinstance(cur, dict):
                cur.pop(path[-1], None)
        for item in ops.get("set", []) or []:
            if not isinstance(item, dict):
                continue
            path = item.get("path")
            if not isinstance(path, (list, tuple)) or not path:
                continue
            cur = res
            for key in path[:-1]:
                if not isinstance(cur.get(key), dict):
                    cur[key] = {}
                cur = cur[key]
            cur[path[-1]] = item.get("value")

    replace_set = set(replace_paths)

    for k, v in new.items():
        if k == "__refs_ops__":
            continue
        path = _path + (k,)
        if path in replace_set:
            res[k] = v                      # <-- REPLACE total de la rama
            continue

        ov = res.get(k)
        if isinstance(ov, dict) and isinstance(v, dict):
            res[k] = merge_refs(ov, v, replace_paths=replace_set, _path=path)
        else:
            res[k] = v                      # listas y escalares se reemplazan
    return res


def replace_list(
    _old: Optional[List[Any]],
    new: Optional[List[Any]],
) -> List[Any]:
    """Reemplaza completamente la lista si el nodo devuelve una nueva."""
    return list(new or [])


# ===========
# LGState
# ==========

class LGState(TypedDict, total=False):
    session_id: UUID
    empresa_id: UUID
    user_id: Optional[UUID]
    canal: str                  # "web" | "whatsapp" | ...
    lang: str                   # "es", "en", ...

    # Contexto no persistido (runnable)
    runnable: Dict[str, Any]

    # Contexto para el LLM (lo que necesita saber del usuario)
    context: Annotated[Dict[str, Any], deep_merge]   # p.ej. {"contact_info": {...}, "timezone": "Europe/Madrid"}
    meta:    Annotated[Dict[str, Any], merge_meta]   # metadatos de traza/diagnóstico
    memory:  Annotated[Dict[str, Any], deep_merge]   # memoria a largo plazo (rolling_summary, etc)

    # Políticas dinámicas (controlan el gating de tools)
    policy: List[str]  # p.ej. ["require_contact_for_servicio", "require_contact_for_anulacion"]

    # Tool calls pendientes (se reemplaza la lista completa)
    pending_tool_calls: Annotated[List[Dict[str, Any]], replace_list]

    # Banderas simples (estado operativo) -> reemplazo completo
    flags: Annotated[List[str], replace_flags]  # p.ej. ["contact_ok","confirmado"]

    # Historial conversacional (LangChain messages)
    # ⬇️ Reducer gobernado por señal:
    #    - strip_now=True        -> limpia TODO prev+batch
    #    - clean_and_add=True    -> limpia SOLO prev y luego añade batch
    messages: Annotated[List[BaseMessage], strip_on_signal_and_add]

    # Referencias reutilizables entre nodos/turnos
    refs: Annotated[Dict[str, Any], merge_refs]

    # 🔹 Estado de flujo de tool / apply_write_tool
    pending_info: Optional[PendingInfo]

    # Métricas / trazas varias
    usage: Optional[Dict[str, int]]
    model_name: Optional[str]
    latency_ms: Optional[int]
