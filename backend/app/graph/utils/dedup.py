# app/graph/utils/dedup.py
from __future__ import annotations

from typing import Callable, Dict, Any, Tuple
import json
import hashlib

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


def compute_fingerprint(
    tool_name: str,
    args: Dict[str, Any],
    strategy: str | None,
) -> Tuple[str, Dict[str, Any]]:
    """
    Despacha a la estrategia pedida. Si no existe, usa 'default'.
    Devuelve (fingerprint, args_norm).

    IMPORTANTE: las estrategias internas se encargan de eliminar de los args
    las claves no funcionales (por ejemplo 'refs') antes de calcular la huella.
    """
    strat = strategy or "default"
    fn = _STRATEGIES.get(strat) or _STRATEGIES["default"]
    return fn(tool_name, args or {})


# ---------------------------
# Helpers
# ---------------------------

def _sha1(data: str) -> str:
    return hashlib.sha1(data.encode("utf-8")).hexdigest()


def _strip_nonfunctional_keys(args: Dict[str, Any]) -> Dict[str, Any]:
    """
    Elimina de los argumentos las claves que no deben influir en la huella
    (por ejemplo, 'refs', que suele contener UUID, fechas, etc. y datos
    de contexto que no forman parte de la identidad funcional de la operación).

    Esto evita problemas de serialización JSON (UUID, date, etc.) y hace que
    el fingerprint solo dependa de los parámetros lógicos de la tool.
    """
    if not args:
        return {}
    return {
        k: v
        for k, v in args.items()
        # Aquí puedes añadir más claves si en el futuro quieres ignorarlas
        if k not in ("refs",)
    }


def _hash_tool_args(tool_name: str, args_norm: Dict[str, Any]) -> str:
    blob = json.dumps(
        {"tool": tool_name, "args": args_norm},
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    logger.debug("FINGERPRINT_BASE:%s", blob, extra={"pretty": True})
    return _sha1(blob)


# ---------------------------
# Estrategias builtin
# ---------------------------

@register_strategy("default")
def strat_default(tool_name: str, args: Dict[str, Any]) -> Tuple[str, Dict[str, Any]]:
    """
    Estrategia por defecto:
    - Elimina claves no funcionales (p.ej. 'refs') de los args.
    - Calcula la huella sobre tool_name + args depurados.
    """
    raw_args = args or {}
    args_norm = _strip_nonfunctional_keys(raw_args)
    logger.debug("ARGS_FP:%s - ARGS_NORM:%s", raw_args, args_norm, extra={"pretty": True})
    return _hash_tool_args(tool_name, args_norm), args_norm


@register_strategy("json_sorted_v1")
def strat_json_sorted_v1(tool_name: str, args: Dict[str, Any]) -> Tuple[str, Dict[str, Any]]:
    """
    Normaliza por ordenación JSON (claves ordenadas) sobre los argumentos
    funcionales (sin 'refs'). Útil si los valores ya vienen limpios.
    """
    raw_args = args or {}
    args_norm = _strip_nonfunctional_keys(raw_args)
    return _hash_tool_args(tool_name, args_norm), args_norm


@register_strategy("orden_upsert_v1")
def strat_orden_upsert_v1(tool_name: str, args: Dict[str, Any]) -> Tuple[str, Dict[str, Any]]:
    """
    Estrategia específica para órdenes: asegura que `orden.zona` influya siempre
    en la huella, aun cuando otras normalizaciones aniden o modifiquen el payload.
    """
    raw_args = args or {}
    args_norm = _strip_nonfunctional_keys(raw_args)

    orden = args_norm.get("orden")
    if isinstance(orden, dict):
        zona = orden.get("zona")
        zona_norm = zona.strip().lower() if isinstance(zona, str) else zona
        # expone la zona normalizada como campo plano auxiliar para el fingerprint
        args_norm["_orden_zona_norm"] = zona_norm

    # Fingerprint debe depender de TODOS los args funcionales; si hay listas o
    # dicts anidados, los ordenamos para obtener estabilidad.
    args_norm = json.loads(json.dumps(args_norm, sort_keys=True, ensure_ascii=False))

    return _hash_tool_args(tool_name, args_norm), args_norm


# --- ejemplo de estrategia específica para usuarios ---

def _normalize_user_args(args: Dict[str, Any]) -> Dict[str, Any]:
    """
    Normaliza argumentos de actualización de usuario. Se aplica sobre args
    ya depurados de claves no funcionales.
    """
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
    """
    Normaliza campos de usuario (nombre/apellidos/email) y calcula la huella.
    También elimina previamente las claves no funcionales (por ejemplo 'refs'),
    de forma coherente con el resto de estrategias.
    """
    raw_args = args or {}
    base_args = _strip_nonfunctional_keys(raw_args)
    args_norm = _normalize_user_args(base_args)
    return _hash_tool_args(tool_name, args_norm), args_norm
