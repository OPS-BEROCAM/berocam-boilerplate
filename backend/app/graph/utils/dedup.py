# app/graph/utils/dedup.py
from __future__ import annotations
from typing import Callable, Dict, Any, Tuple
import json, hashlib
from app.graph.utils.logger import logger

# ---------------------------
# Registry
# ---------------------------
_STRATEGIES: Dict[str, Callable[[str, Dict[str, Any]], Tuple[str, Dict[str, Any]]]] = {}

def register_strategy(name: str):
    """Decorator para registrar una estrategia (tool_name, args) -> (fingerprint, args_norm)."""
    def _wrap(fn: Callable[[str, Dict[str, Any]], Tuple[str, Dict[str, Any]]]):
        _STRATEGIES[name] = fn
        return fn
    return _wrap

def compute_fingerprint(tool_name: str, args: Dict[str, Any], strategy: str | None) -> Tuple[str, Dict[str, Any]]:
    """
    Despacha a la estrategia pedida. Si no existe, usa 'default'.
    Devuelve (fingerprint, args_norm).
    """
    strat = strategy or "default"
    fn = _STRATEGIES.get(strat) or _STRATEGIES["default"]
    return fn(tool_name, args)

# ---------------------------
# Helpers
# ---------------------------
def _sha1(data: str) -> str:
    return hashlib.sha1(data.encode("utf-8")).hexdigest()

def _hash_tool_args(tool_name: str, args_norm: Dict[str, Any]) -> str:
    blob = json.dumps({"tool": tool_name, "args": args_norm}, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    logger.debug("FINGERPRING_BASE:%s",blob,extra={"pretty":True})
    return _sha1(blob)
    
# ---------------------------
# Estrategias builtin
# ---------------------------
@register_strategy("default")
def strat_default(tool_name: str, args: Dict[str, Any]) -> Tuple[str, Dict[str, Any]]:
    """Sin normalización: hash de tool + args tal cual."""
    args_norm = args or {}
    logger.debug("ARGS_FP:%s-ARGS_NORM:%s",args,args_norm,extra={"pretty":True})
    return _hash_tool_args(tool_name, args_norm), args_norm
    

@register_strategy("json_sorted_v1")
def strat_json_sorted_v1(tool_name: str, args: Dict[str, Any]) -> Tuple[str, Dict[str, Any]]:
    """Normaliza por ordenación JSON (claves ordenadas). Útil si los valores ya vienen limpios."""
    args_norm = args or {}
    return _hash_tool_args(tool_name, args_norm), args_norm

# --- ejemplo de estrategia específica para usuarios ---
def _normalize_user_args(args: Dict[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for k in ("nombre", "apellido_1", "apellido_2", "email"):
        v = args.get(k)
        if v is None:
            continue
        if isinstance(v, str):
            v = v.strip()
            if k == "email":
                v = v.lower()
        out[k] = v
    return out

@register_strategy("user_update_v1")
def strat_user_update_v1(tool_name: str, args: Dict[str, Any]) -> Tuple[str, Dict[str, Any]]:
    """Normaliza campos de usuario (nombre/apellidos/email) y hashea."""
    args_norm = _normalize_user_args(args or {})
    return _hash_tool_args(tool_name, args_norm), args_norm
