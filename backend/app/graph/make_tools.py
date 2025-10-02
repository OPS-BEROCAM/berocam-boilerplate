# app/gra    print(f"Tools Permitidas: %{permitidas} por los flags: {flags}")ph/make_tools.py
from __future__ import annotations

import importlib
import logging
import pkgutil
from typing import Any, Dict, List, Optional, Iterable, Callable
from uuid import UUID
from sqlalchemy.orm import Session
import logging

# Paquete donde residen los módulos de tools (cada módulo expone build_tools(ctx) -> List[Tool])
TOOLS_PACKAGE = "app.graph.tools_pkg"


# ---------------- Descubrimiento de módulos ----------------

<<<<<<< HEAD

=======
>>>>>>> 9897b1e7da81d4ed7788626fd341f37b8e408a77
def _iter_modules(pkg_name: str):
    """
    Devuelve los nombres completos de los submódulos (archivos .py) dentro de pkg_name.
    """
    pkg = importlib.import_module(pkg_name)
    for m in pkgutil.iter_modules(pkg.__path__, pkg.__name__ + "."):
        if not m.ispkg:
            yield m.name  # p.ej.: "app.graph.tools_pkg.upsert_drafts_tools"


# ---------------- Helpers de flags y DNF ----------------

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


def _tool_name(tool: Any) -> str:
    """
    Extrae un nombre/ID amigable de la tool.
    Prioriza: tool.name -> tool.metadata['name'] -> nombre de clase.
    """
    for attr in ("name", "tool_name", "id"):
        if hasattr(tool, attr) and getattr(tool, attr):
            return str(getattr(tool, attr))
    meta = getattr(tool, "metadata", {}) or {}
    if isinstance(meta, dict) and meta.get("name"):
        return str(meta["name"])
    return getattr(tool, "__class__", type(tool)).__name__


def _match_tags(tool: Any, allow: set[str], deny: set[str]) -> bool:
    """
    Filtro por tags (opcionales) definidos en tool.metadata['tags'].
    - deny: si intersecta, se descarta.
    - allow: si se especifica, debe haber intersección para aceptar.
    """
    tags = set((getattr(tool, "metadata", {}) or {}).get("tags", []) or [])
    if deny and (tags & deny):
        return False
    if allow:
        return bool(tags & allow)
    return True


def classify_tools(built_list: Iterable[Any], flags: Any, logger: Optional[logging.Logger] = None) -> tuple[List[Any], List[Any], List[Any]]:
    """
    Devuelve (permitidas, no_permitidas, obligadas) como listas de TOOLS (objetos).
    Reglas:
      - allow (DNF): si está vacío o ausente -> permitido por defecto.
      - forbid (DNF): si se cumple -> NO permitida (tiene prioridad).
      - policies (DNF): si se cumple -> obligada (además de permitida).
    """
    has_flag = _has_flag_pred(flags)

    permitidas: List[Any] = []
    no_permitidas: List[Any] = []
    obligadas: List[Any] = []

    for tool in built_list:
        meta = getattr(tool, "metadata", {}) or {}
        allow_dnf  = meta.get("allow", [])
        forbid_dnf = meta.get("forbid", [])
        policy_dnf = meta.get("policies", [])

        is_forbid   = eval_dnf(forbid_dnf, has_flag) if forbid_dnf else False
        is_allowed  = eval_dnf(allow_dnf, has_flag) if allow_dnf else True
        is_required = eval_dnf(policy_dnf, has_flag) if policy_dnf else False

        if is_forbid:
            no_permitidas.append(tool)
            continue

        if is_allowed:
            permitidas.append(tool)
            if is_required:
                obligadas.append(tool)
     
    
    return permitidas, no_permitidas, obligadas


# ---------------- Constructor principal ----------------

# ---------------- Constructor principal ----------------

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
    only_modules: Optional[List[str]] = None,   # p.ej. ["upsert_drafts_tools","create_orden_tool"]
    allow_tags: Optional[List[str]] = None,     # p.ej. ["read","write"]
    deny_tags: Optional[List[str]] = None,      # p.ej. ["admin"]
):
    """
    Descubre y carga tools desde todos los módulos de TOOLS_PACKAGE.
    Devuelve: (permitidas, no_permitidas_nombres, obligadas)
      - permitidas: lista de objetos Tool
      - no_permitidas_nombres: lista de nombres (str) solo a modo informativo/log
      - obligadas: lista de objetos Tool
    """
    logger = logger or logging.getLogger(__name__)

    # Contexto compartido para build_tools(ctx)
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

    allow = set(allow_tags or [])
    deny = set(deny_tags or [])

    allowed_acc: List[Any] = []
    forbidden_acc: List[Any] = []
    mandatory_acc: List[Any] = []

    # 1) Cargamos TODAS las tools de TODOS los módulos y aplicamos filtros por tags + dedupe
    all_built: List[Any] = []
    seen: set[str] = set()

    for mod_name in _iter_modules(TOOLS_PACKAGE):
        # Si se indicó only_modules, limitamos por nombre de archivo (sin el path)
        # Si se indicó only_modules, limitamos por nombre de archivo (sin el path)
        if only_modules and mod_name.rsplit(".", 1)[-1] not in only_modules:
            continue

        try:
            mod = importlib.import_module(mod_name)
        except Exception:
            logger.exception("Error importando módulo de tools: %s", mod_name)
            continue

        if not hasattr(mod, "build_tools"):
            logger.debug("Módulo %s sin build_tools(ctx); se ignora.", mod_name)
            continue

        try:
            built = mod.build_tools(ctx)
        except Exception:
            logger.exception("Error ejecutando build_tools en %s", mod_name)
            continue

        if not built:
            logger.debug("Módulo %s no devolvió tools.", mod_name)
            continue 
        
            continue

        built_list = built if isinstance(built, list) else [built]

        for t in built_list:
            # Filtro por tags
            if not _match_tags(t, allow, deny):
                continue
            # Dedupe por nombre lógico
            name = _tool_name(t)
            if name in seen:
                continue
            seen.add(name)
            all_built.append(t)

    # 2) Clasificamos una sola vez sobre el conjunto agregado
    permitidas, no_permitidas, obligadas = classify_tools(all_built, ctx["flags"])

    # 3) Logging amigable y retorno
    def _names(lst: List[Any]) -> List[str]:
        return [_tool_name(t) for t in lst]

    logger.debug("Tools permitidas: %s  flags=%s", _names(permitidas), ctx["flags"])
    if no_permitidas:
        logger.debug("Tools NO permitidas: %s", _names(no_permitidas))
    if obligadas:
        logger.debug("Tools obligadas: %s", _names(obligadas))

    # Por compatibilidad: devolvemos nombres para las no_permitidas
    return permitidas, _names(no_permitidas), obligadas
