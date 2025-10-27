from __future__ import annotations

import importlib
import logging
from app.utils.logger import logger
import pkgutil
import threading
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Iterable, Callable, Tuple
from uuid import UUID

from sqlalchemy.orm import Session
from typing import Union
 


# Paquete donde residen los módulos de tools (cada módulo expone build_tools(ctx) -> List[Tool])
TOOLS_PACKAGE = "app.graph.tools_pkg"

# ============================================================
# ============ CACHÉ GLOBAL: CATÁLOGO + BUILDERS ============
# ============================================================

@dataclass(frozen=True)
class ToolSpec:
    """Entrada estática de catálogo para una Tool (sin instanciar)."""
    name: str
    module_name: str
    metadata: Dict[str, Any]
    # builder: recibe ctx del turno y devuelve la instancia real de la tool
    builder: Callable[[Dict[str, Any]], Any]

# Caché thread-safe
_CATALOG_LOCK = threading.RLock()
_MODULES_CACHED: Optional[List[str]] = None
_SPECS_CACHED: Optional[List[ToolSpec]] = None
_META_BY_NAME: Optional[Dict[str, Dict[str, Any]]] = None  # para utilidades como is_confirmed


# ============================================================
# ================== UTILIDADES DE CATALÓGO ==================
# ============================================================

def _iter_module_names(pkg_name: str) -> List[str]:
    """Lista nombres completos de submódulos (archivos .py) dentro de un paquete."""
    pkg = importlib.import_module(pkg_name)
    return [m.name for m in pkgutil.iter_modules(pkg.__path__, pkg.__name__ + ".") if not m.ispkg]


def _tool_name(tool: Any) -> str:
    """Extrae nombre lógico de la tool (name -> metadata['name'] -> nombre de clase)."""
    for attr in ("name", "tool_name", "id"):
        if hasattr(tool, attr) and getattr(tool, attr):
            return str(getattr(tool, attr))
    meta = getattr(tool, "metadata", {}) or {}
    if isinstance(meta, dict) and meta.get("name"):
        return str(meta["name"])
    return getattr(tool, "__class__", type(tool)).__name__


def _to_list(x) -> List[Any]:
    return list(x) if isinstance(x, (list, tuple)) else ([] if x is None else [x])


def _to_dnf(value) -> List[List[str]]:
    """
    Normaliza allow/forbid/policies (que a veces llegan como [], ["flag"] o [["a","b"]]) a DNF.
    - []           -> []
    - ["a"]        -> [["a"]]
    - [["a"],["b"]]-> [["a"],["b"]]
    """
    if value is None:
        return []
    if not isinstance(value, list):
        return [[str(value)]]
    if not value:
        return []
    # Si ya parece DNF (lista de listas)
    if all(isinstance(v, list) for v in value):
        return [[str(f) for f in conj] for conj in value]
    # Si es lista plana de flags -> cada flag es una conjunción de 1 elemento
    return [[str(v)] for v in value]


def _extract_metadata(tool: Any) -> Dict[str, Any]:
    """Metadata normalizada (tags/allow/forbid/policies en DNF; booleanos bien tipados)."""
    raw = getattr(tool, "metadata", {}) or {}
    meta: Dict[str, Any] = dict(raw)  # copia superficial

    # Normaliza tags
    tags = meta.get("tags", []) or []
    meta["tags"] = [str(t) for t in (tags if isinstance(tags, (list, tuple)) else [tags])]

    # Normaliza allow/forbid/policies (acepta 'policy' por compatibilidad)
    allow = meta.get("allow", [])
    forbid = meta.get("forbid", [])
    policies = meta.get("policies", meta.get("policy", []))

    meta["allow"] = _to_dnf(allow)
    meta["forbid"] = _to_dnf(forbid)
    meta["policies"] = _to_dnf(policies)

    # Normaliza confirmation  
    meta["confirmation"] = bool(meta.get("confirmation", "Runtime"))

    # Nivel / prioridad si existen
    if "level" in meta:
        try:
            meta["level"] = int(meta["level"])
        except Exception:
            pass
    if "priority" in meta:
        try:
            meta["priority"] = int(meta["priority"])
        except Exception:
            pass

    # Nombre lógico garantizado
    if "name" not in meta or not meta["name"]:
        meta["name"] = _tool_name(tool)

    return meta


def _ensure_catalog(logger: logging.Logger, *, force_reload: bool = False) -> List[ToolSpec]:
    """
    Construye UNA VEZ el catálogo estático:
    - Descubre módulos con build_tools
    - Ejecuta build_tools con ctx dummy para leer name/metadata (sin ligar contexto real)
    - Crea un 'builder' por nombre que, con ctx REAL del turno, reconstruye y selecciona la tool correcta
    """
    global _MODULES_CACHED, _SPECS_CACHED, _META_BY_NAME
    with _CATALOG_LOCK:
        if _SPECS_CACHED is not None and not force_reload:
            return _SPECS_CACHED

        module_names = _iter_module_names(TOOLS_PACKAGE)
        _MODULES_CACHED = module_names

        specs: List[ToolSpec] = []
        meta_by_name: Dict[str, Dict[str, Any]] = {}

        # ctx dummy solo para introspección (NO debe atar estado)
        dummy_ctx: Dict[str, Any] = {
            "db": None,
            "session_id": None,
            "empresa_id": None,
            "user_id": None,
            "policy": {},
            "flags": {},
            "timezone": None,
            "logger": logger,
        }

        for mod_name in module_names:
            try:
                mod = importlib.import_module(mod_name)
            except Exception:
                logger.exception("Error importando módulo de tools: %s", mod_name)
                continue

            if not hasattr(mod, "build_tools"):
                logger.debug("Módulo %s sin build_tools(ctx); se ignora.", mod_name)
                continue

            try:
                built = mod.build_tools(dummy_ctx)
                tools_list = built if isinstance(built, list) else [built]
            except Exception:
                logger.exception("Error ejecutando build_tools (dummy) en %s", mod_name)
                continue

            # Crea builder por nombre
            def make_builder(name: str, module_name: str) -> Callable[[Dict[str, Any]], Any]:
                def _builder(ctx: Dict[str, Any]):
                    try:
                        _mod = importlib.import_module(module_name)
                        _built = _mod.build_tools(ctx)
                        _lst = _built if isinstance(_built, list) else [_built]
                        for _t in _lst:
                            if _tool_name(_t) == name:
                                return _t
                        return None
                    except Exception:
                        logger.exception("Error construyendo tool '%s' en %s", name, module_name)
                        return None
                return _builder

            for t in tools_list:
                name = _tool_name(t)
                meta = _extract_metadata(t)
                builder = make_builder(name, mod_name)
                specs.append(ToolSpec(name=name, module_name=mod_name, metadata=meta, builder=builder))
                meta_by_name[name] = meta

        _SPECS_CACHED = specs
        _META_BY_NAME = meta_by_name
        return specs


# ============================================================
# ================== FILTRADO Y CLASIFICACIÓN ================
# ============================================================

def _has_flag_pred(flags: Any) -> Callable[[str], bool]:
    """
    Normaliza flags a un predicado has(flag)->bool.
    - dict: True si flags[flag] es truthy
    - set/list/tuple: True si la flag está presente
    """
    if isinstance(flags, dict):
        return lambda f: bool(flags.get(f, False))
    if isinstance(flags, (set, list, tuple)):
        s = set(flags)
        return lambda f: f in s
    raise TypeError("flags debe ser dict o colección de strings")


def eval_dnf(dnf: List[List[str]], has_flag: Callable[[str], bool]) -> bool:
    """
    dnf: lista de listas (DNF). Cada sublista es un AND, la lista externa es OR.
    """
    if not dnf:
        return False
    return any(all(has_flag(flag) for flag in conj) for conj in dnf)


def _match_tags_meta(meta: Dict[str, Any], allow: set[str], deny: set[str]) -> bool:
    """
    Filtro por tags (opcionales) definidos en metadata['tags'].
    - deny: si intersecta, se descarta.
    - allow: si se especifica, debe haber intersección para aceptar.
    """
    tags = set(meta.get("tags", []) or [])
    if deny and (tags & deny):
        return False
    if allow:
        return bool(tags & allow)
    return True


def classify_specs(
    specs: Iterable[ToolSpec],
    flags: Any
) -> tuple[List[ToolSpec], List[ToolSpec], List[ToolSpec]]:
    """
    Devuelve (permitidas, no_permitidas, obligadas) como listas de ToolSpec (no instanciadas).
    Reglas:
      - allow (DNF): si está vacío o ausente -> permitido por defecto.
      - forbid (DNF): si se cumple -> NO permitida (tiene prioridad).
      - policies (DNF): si se cumple -> obligada (además de permitida).
    """
    has_flag = _has_flag_pred(flags)

    permitidas: List[ToolSpec] = []
    no_permitidas: List[ToolSpec] = []
    obligadas: List[ToolSpec] = []

    for spec in specs:
        meta = spec.metadata or {}
        allow_dnf  = meta.get("allow", [])
        forbid_dnf = meta.get("forbid", [])
        policy_dnf = meta.get("policies", [])

        is_forbid   = eval_dnf(forbid_dnf, has_flag) if forbid_dnf else False
        is_allowed  = eval_dnf(allow_dnf, has_flag) if allow_dnf else True
        is_required = eval_dnf(policy_dnf, has_flag) if policy_dnf else False

        if is_forbid:
            no_permitidas.append(spec)
            continue
        if is_allowed:
            permitidas.append(spec)
            if is_required:
                obligadas.append(spec)

    return permitidas, no_permitidas, obligadas


# ============================================================
# ====================== make_tools ==========================
# ============================================================

def make_tools(
    *,
    db: Session,
    session_id: UUID,
    empresa_id: UUID,
    user_id: Optional[UUID],
    policy: Dict[str, Any],
    flags: Any,                       # lista/dict de flags; _has_flag_pred lo normaliza
    timezone: Optional[str] = None,
    logger: Optional[logging.Logger] = None,
    # Filtros opcionales:
    only_modules: Optional[List[str]] = None,   # p.ej. ["upsert_drafts_tools","orden_upsert_tool"]
    allow_tags: Optional[List[str]] = None,     # p.ej. ["read","write"]
    deny_tags: Optional[List[str]] = None,      # p.ej. ["admin"]
    force_reload: bool = False,                 # hot-reload opcional en dev
):
    """
    Descubre (una vez) y filtra tools basadas en metadata estática;
    instancia solo las necesarias con el contexto REAL del turno.

    Devuelve: (permitidas, no_permitidas_nombres, obligadas)
      - permitidas: lista de objetos Tool (instanciadas)
      - no_permitidas_nombres: lista de nombres (str)
      - obligadas: lista de objetos Tool (instanciadas)
    """
    specs = _ensure_catalog(logger, force_reload=force_reload)

    # 1) Filtros por módulo y tags (sobre metadata, sin instanciar)
    if only_modules:
        only = set(only_modules)
        specs = [s for s in specs if s.module_name.rsplit(".", 1)[-1] in only]

    allow = set(allow_tags or [])
    deny  = set(deny_tags  or [])
    if allow or deny:
        specs = [s for s in specs if _match_tags_meta(s.metadata, allow, deny)]

    # 2) Clasificación por flags (sobre metadata, sin instanciar)
    permitidas_specs, no_permitidas_specs, obligadas_specs = classify_specs(specs, flags)

    # 3) Instanciación mínima: construir solo las seleccionadas
    ctx: Dict[str, Any] = {
        "db": db,
        "session_id": session_id,
        "empresa_id": empresa_id,
        "user_id": user_id,
        "policy": policy,
        "flags": flags,
        "timezone": timezone,
        "logger": logger,
    }

    def _instantiate(selected_specs: List[ToolSpec]) -> List[Any]:
        out: List[Any] = []
        seen: set[str] = set()
        # Agrupar por módulo para amortizar llamadas si lo prefieres:
        # aquí usamos el builder por spec (limpio y suficiente)
        for spec in selected_specs:
            if spec.name in seen:
                continue
            inst = spec.builder(ctx)
            if inst is not None:
                out.append(inst)
                seen.add(spec.name)
        return out

    permitidas = _instantiate(permitidas_specs)
    obligadas  = _instantiate(obligadas_specs)

    def _names_tpl(lst: List[ToolSpec]) -> List[str]:
        return [s.name for s in lst]

    logger.debug("Tools permitidas: %s  flags=%s", _names_tpl(permitidas_specs), flags)
    if no_permitidas_specs:
        logger.debug("Tools NO permitidas: %s", _names_tpl(no_permitidas_specs))
    if obligadas_specs:
        logger.debug("Tools obligadas: %s", _names_tpl(obligadas_specs))

    # Por compatibilidad: devolvemos nombres para las no_permitidas
    return permitidas, _names_tpl(no_permitidas_specs), obligadas

def _as_tool_name(x: Any) -> str | None:
    """
    Devuelve el nombre de la tool si existe, o None.
    Acepta tanto strings como objetos con atributo `.name`.
    """
    if x is None:
        return None
    if isinstance(x, str):
        return x
    name = getattr(x, "name", None)
    if isinstance(name, str):
        return name
    return str(x) if x else None


def is_confirmed(tool_or_name: str | Any) -> bool:
    """
    Devuelve el modo de confirmación de la tool, siendo "Runtime" por defecto
    Usa _META_BY_NAME indexado por nombre (str).
         
    """
    name = _as_tool_name(tool_or_name)
    if not name:
        return "Runtime"

    meta = (_META_BY_NAME or {}).get(name)
    if not meta:
        return "Runtime"

    return not meta.get("confirmation", "Runtime")