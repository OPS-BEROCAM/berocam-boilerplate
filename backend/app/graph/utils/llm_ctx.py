# app/graph/utils/llm_ctx.py
from __future__ import annotations
from typing import Any, Dict, Optional, List
from app.graph.utils.confirm_flow  import get_pending
from sqlalchemy.orm import Session

from uuid import UUID
from app.crud.user import get_user_by_id
import logging
from  app.utils.logger import logger
from langchain_core.messages import HumanMessage, BaseMessage

SENSITIVE_KEYS = {"token", "password", "secret", "authorization", "apikey", "apiKey"}

def _sanitize(o: Any, max_str: int | None = None, depth: int = 0, max_depth: int = 5) -> Any:
    if depth > max_depth:
        return "<…>"
    if isinstance(o, str):
        if isinstance(max_str, int) and max_str > 0 and len(o) > max_str:
            return o[:max_str] + "…"
        return o
    if isinstance(o, (int, float, bool)) or o is None:
        return o
    if isinstance(o, dict):
        out = {}
        for k, v in o.items():
            if k and k.lower() in SENSITIVE_KEYS:
                out[k] = "<redacted>"
            else:
                out[k] = _sanitize(v, max_str, depth + 1, max_depth)
        return out
    if isinstance(o, list):
        return [_sanitize(x, max_str, depth + 1, max_depth) for x in o]
    return str(o)

def _cap_list(val: Any, n: int = 8) -> Any:
    """
    Si es lista, devuelve como mucho los primeros `n` elementos.
    Si no es lista, devuelve el valor tal cual (no lo sustituye por []).
    """
    if isinstance(val, list):
        return val[:n]
    return val

def _pick(d: Dict[str, Any], keys: List[str]) -> Dict[str, Any]:
    return {k: d.get(k) for k in keys if k in d}

# ---- ESPEC: define qué vistas del estado (refs) se exponen al LLM ----
# Puedes ampliar con otros dominios (agenda_ctx, account_ctx, etc.)
LLM_VIEWS_SPEC: Dict[str, Dict[str, Any]] = {
    "address": {
        "path": ["refs", "address_ctx"],           # de dónde leer en state
        "keys": [                                   # qué campos incluir
            "selected_address_id",
            "selected_address",
            "address_list",
            "address_list_raw",
            
        ],
        "caps": {                                   # límites por campo (opcional)
         },

    },
    "account":  {
        "path": ["refs", "account_ctx"],          # de dónde leer en state
        "keys": [            
            "account_list",
            "account_list_raw",
        ],
        "caps": {                                   # límites por campo (opcional)
          },

    },   
    "user": {
        "path": ["refs", "user_ctx"],
         "keys": {
            "nombre",
            "email",
            "apellido_1",
            "apellido_2",
            "telefono_contacto",
             },
         "caps":{}
    
    },
    # Órdenes vivas (se llena en runners.py → refs.orders_ctx.orders)
    "orders": {
        "path": ["refs", "orders_ctx"],
        "keys": {
            "orders",
        },
        "caps": {},
    },
    # Accesos creados por el usuario (se llena en runners.py → refs.access_ctx.access_list)
    "accesses": {
        "path": ["refs", "access_ctx"],
        "keys": {
            "access_list",
        },
        "caps": {},
    },
    # Vista de selección de entidad (ids seleccionados)
    "selected": {
        "path": ["refs", "selected_ctx"],
        "keys": {
            "selected_order_id",
            "selected_account_id",
            "selected_address_id",
            "selected_access_id",
            "selected_quotation",
        },
        "caps": { },
    },
    # "agenda": {...},  # ejemplo para añadir más dominios
}

def _build_views(state: Dict) -> Dict[str, Any]:
    views: Dict[str, Any] = {}
    for view_name, spec in LLM_VIEWS_SPEC.items():
        # navegar a refs.subarbol
        cur = state
        for part in spec.get("path", []):
            cur = cur.get(part) if isinstance(cur, dict) else None
            if cur is None:
                break
        if not isinstance(cur, dict):
            continue
        data = _pick(cur, spec.get("keys", []))
         
        # capping de listas largas
        caps = spec.get("caps", {})
        for k, cap in caps.items():
            if k in data:
                data[k] = _cap_list(data[k], cap)
        if data:
            views[view_name] = _sanitize(data)
    return views

def _sanitize(o: Any, max_str: int | None = None, depth: int = 0, max_depth: int = 5) -> Any:
    if depth > max_depth:
        return "<…>"
    if isinstance(o, str):
        if isinstance(max_str, int) and max_str > 0 and len(o) > max_str:
            return o[:max_str] + "…"
        return o
    if isinstance(o, (int, float, bool)) or o is None:
        return o
    if isinstance(o, dict):
        out = {}
        for k, v in o.items():
            if k and k.lower() in SENSITIVE_KEYS:
                out[k] = "<redacted>"
            else:
                out[k] = _sanitize(v, max_str, depth + 1, max_depth)
        return out
    if isinstance(o, list):
        return [_sanitize(x, max_str, depth + 1, max_depth) for x in o]
    return str(o)

# --------- NUEVO: resumen por profundidad ---------

def _count_label(value: Any) -> str:
    """
    Devuelve una etiqueta de conteo amigable para dicts/listas u otros tipos.
    """
    try:
        if isinstance(value, dict):
            return f"{len(value)} claves"
        if isinstance(value, list):
            return f"{len(value)} elementos"
        # Para otros tipos, no tiene sentido contar: devolvemos representación corta
        return value
    except Exception:
        return value

def _summarize_by_depth(
    obj: Any,
    depth: int = 1,
    cutoff_level: int = 3,
) -> Any:
    """
    A partir de cutoff_level (incluido), sustituye el contenido por conteos.
    Nivel raíz = 1. Ejemplo:
      - nivel 1: LLM_CTX
      - nivel 2: 'views', 'pending_info'
      - nivel 3: 'address', 'agenda' (aquí ya se muestran conteos)
    """
    # Si ya estamos en el nivel de corte o más profundo, convertir a conteo.
    if depth >= cutoff_level:
        return _count_label(obj)

    if isinstance(obj, dict):
        out: Dict[str, Any] = {}
        for k, v in obj.items():
            out[k] = _summarize_by_depth(v, depth + 1, cutoff_level)
        return out

    if isinstance(obj, list):
        # Antes del corte, permitimos bajar un nivel más
        return [_summarize_by_depth(v, depth + 1, cutoff_level) for v in obj]

    # Primitivos/strings se dejan tal cual antes del corte
    return obj

def build_llm_ctx_summary(llm_ctx: Dict[str, Any], cutoff_level: int = 3) -> Dict[str, Any]:
    """
    1) Sanea (redacta/trunca) el ctx.
    2) Aplica resumen por profundidad: desde `cutoff_level` muestra solo conteos.
    Retorna un dict apto para loggear o mostrar.
    """
    sanitized = _sanitize(llm_ctx)
    summarized = _summarize_by_depth(sanitized, depth=1, cutoff_level=cutoff_level)
    return summarized

def _get_last_user_message(state: Dict[str, Any]) -> str:
    """
    Devuelve el contenido del último HumanMessage del historial,
    o cadena vacía si no hay ninguno.
    Se usa para dar contexto al agente auxiliar sin pasarle todo el histórico.
    """
    msgs = state.get("messages") or []
    if not isinstance(msgs, list):
        return ""
    for m in reversed(msgs):
        if isinstance(m, HumanMessage):
            content = getattr(m, "content", "")
            # HumanMessage normalmente tiene content str, pero por si acaso:
            if isinstance(content, str):
                return content
            try:
                return str(content)
            except Exception:
                return ""
    return ""


def build_llm_ctx(state: Dict,skip_user = False) -> Dict:
    """
    Devuelve un objeto compacto para el LLM con:
      - pending_info: snapshot del flujo de confirmación (o null)
      - views: vistas de dominio (address, agenda, etc.) capadas y saneadas
      - last_turn_indication: indicación estructurada del turno anterior (si existe)
      - last_user_turn: marca temporal legible del último turno de usuario
      - last_user_message: último mensaje de usuario en texto plano
      - last_tool: bloque compacto con la última tool para el LLM (si existe)
      - main_flow: cadena INTENT:OBJECT del flujo principal actual
      - saludo: flag para saludo inicial/retoma
      - flags: lista de flags de estado
    """
    
    # --- pending_info limpio y acotado ---
    p = get_pending(state)
    if p:
        allowed = {"stage", "tool", "args", "why", "ask_spec",  "message", "ts", "call_id", "error_count"}
        pending_info = _sanitize({k: p.get(k) for k in allowed if k in p})
        pending_info = None if pending_info == {} else pending_info
        
    else:
        pending_info = None
        
    # --- vistas de dominio desde refs.*_ctx ---
    views = _build_views(state)  # {"address": {...}, ...}
     
    # === exponer la indicación del turno anterior ===
    lti = (state.get("refs") or {}).get("last_turn_indication")
    if isinstance(lti, dict) and lti.get("text"):
        last_turn_indication = _sanitize(
            {
                "text": str(lti.get("text", "")),
                "from_tool": lti.get("from_tool"),
                "ts": lti.get("ts"),
            },
            max_str=300,
        )
    else:
        last_turn_indication = None

    runtime_message_raw = (state.get("refs") or {}).get("runtime_message")
    runtime_message = (
        _sanitize(str(runtime_message_raw), max_str=500)
        if runtime_message_raw
        else None
    )
  
    
    # --- info básica de flujo y usuario ---
    last_user_turn = ((state.get("refs") or {}).get("last_user_turn")) or ""
    main_flow =str(((state.get("refs") or {}).get("main_flow")) or "")
    main_flow_candidate =str(((state.get("refs") or {}).get("main_flow_candidate")) or "")
    saludo = (state.get("refs") or {}).get("saludo")
    
    # Último mensaje humano del historial, para que el auxiliar
    # sepa qué se le pidió sin ver toda la conversación.
    last_user_message_raw = _get_last_user_message(state)
    last_user_message = _sanitize(last_user_message_raw, max_str=500)
    
    # --- meta de la última tool ejecutada (llm_last_tool) ---
    meta = state.get("meta") or {}
    llm_last_tool_raw = meta.get("llm_last_tool")
    if isinstance(llm_last_tool_raw, dict) and llm_last_tool_raw:
        # Cap opcional de args_pretty (si existe) para no inflar el prompt
        llm_last_tool_capped = dict(llm_last_tool_raw)
        if isinstance(llm_last_tool_capped.get("args_pretty"), list):
            llm_last_tool_capped["args_pretty"] = _cap_list(llm_last_tool_capped["args_pretty"], n=8)
        llm_last_tool = _sanitize(llm_last_tool_capped)
    else:
        llm_last_tool = None
    
    # -------------------------------------------------------------------  # LLM_LAST_TOOL_META_CHANGE

    llm_ctx = {
        "uil": (state.get("lang") or (state.get("refs") or {}).get("lang")),
        "pending_info": pending_info,
        "views": views or None,
        "last_turn_indication": last_turn_indication,
        "runtime_message": runtime_message,
        "last_user_turn": last_user_turn,
        "last_user_message": last_user_message,
        "last_tool": llm_last_tool,    # LLM_LAST_TOOL_META_CHANGE
        "main_flow": main_flow,
        "main_flow_candidate": main_flow_candidate,
        "saludo": saludo,
        #"skip_user_turn": str(skip_user), 
        "flags": list(state.get("flags") or []),
    }

    #log
    # ger.info("LLM_CTX (compact): %s", build_llm_ctx_summary(llm_ctx,cutoff_level=5),extra={"pretty":True})
    return  llm_ctx


def get_user_ctx (db: Session, *, user_id: UUID ) -> dict[str, bool]:
    """
    Obtenemos los datos de usuario
    """
    user = get_user_by_id(db,user_id)
    if not user:
        return False
    return {
                 "nombre":  user.nombre,
                 "email":  user.email,
                 "apellido_1": user.apellido_1,
                 "apellido_2" :user.apellido_2,
                 "telefono_contacto": user.telefono_contacto    
            }
    
from app.graph.tools_pkg.direcciones_tool import AddressTools
