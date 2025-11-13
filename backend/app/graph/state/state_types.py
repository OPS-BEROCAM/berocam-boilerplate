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
    ("client_ctx",),
    # añade aquí otras vistas volátiles si quieres:
    # ("views", "orders"),
    # ("views", "accounts"),
}


def deep_merge(a: Dict[str, Any], b: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(a)
    for k, v in b.items():
        if k in out and isinstance(out[k], dict) and isinstance(v, dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = v
    return out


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
) -> List[BaseMessage]:
    """
    Reducer gobernado por dos señales:

    1) strip_now:
       - Siempre concatena old + new.
       - Si en 'new' hay SystemMessage con additional_kwargs[strip_now]=True:
           · Limpia TODO el acumulado (old+new):
             - elimina ToolMessage,
             - limpia AIMessage (quita tool_calls; si sin texto → content=""),
             - elimina la propia señal.
       - Uso típico: fin de turno de tools o cuando se han propuesto tools
         que no se van a ejecutar y se quiere dejar el histórico LIMPIO
         antes de la siguiente llamada al LLM.

    2) clean_and_add:
       - Si en 'new' hay SystemMessage con additional_kwargs[clean_and_add]=True
         y NO hay strip_now:
           · Limpia SOLO el histórico previo (old):
             - elimina ToolMessage,
             - limpia AIMessage (quita tool_calls),
           · Añade el batch casi tal cual, sin la propia señal.
       - Uso típico: “resetear” el histórico anterior y a continuación
         introducir un nuevo bloque de mensajes que ya vienen saneados.

    Si no hay ninguna señal, actúa como append puro (old + new).
    """
    prev = list(old or [])
    batch = list(new or [])

    # 1) Señal clásica: strip_now -> limpia TODO prev+batch (comportamiento anterior)
    if any(_is_strip_signal(m) for m in batch):
        out = prev + batch
        cleaned: List[BaseMessage] = []
        for m in out:
            # quitar la propia señal
            if _is_strip_signal(m):
                continue
            # eliminar ToolMessage
            if isinstance(m, ToolMessage):
                continue
            # limpiar AI con tool_calls (o sin ellos) para homogeneizar
            if isinstance(m, AIMessage):
                cleaned.append(_clean_ai(m))
                continue
            # resto pasa tal cual (Human/System)
            cleaned.append(m)
        return cleaned

    # 2) Nuevo modo: clean_and_add -> limpia SOLO prev y luego añade batch saneado
    if any(_is_clean_and_add_signal(m) for m in batch):
        # limpiar SOLO el histórico previo
        cleaned_prev: List[BaseMessage] = []
        for m in prev:
            if isinstance(m, ToolMessage):
                continue
            if isinstance(m, AIMessage):
                cleaned_prev.append(_clean_ai(m))
                continue
            cleaned_prev.append(m)

        # el batch se añade casi tal cual, quitando la propia señal
        cleaned_batch: List[BaseMessage] = []
        for m in batch:
            if _is_clean_and_add_signal(m):
                continue  # no persistimos la señal
            cleaned_batch.append(m)

        return cleaned_prev + cleaned_batch

    # 3) Sin ninguna señal -> append normal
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
    replace_set = set(replace_paths)

    for k, v in new.items():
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
    meta:    Annotated[Dict[str, Any], deep_merge]   # metadatos de traza/diagnóstico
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
