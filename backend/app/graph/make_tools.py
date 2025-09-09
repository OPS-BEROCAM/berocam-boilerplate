
from __future__ import annotations

import importlib
import logging
import pkgutil
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID
from sqlalchemy.orm import Session

# Paquete donde colocaremos los módulos con tools
TOOLS_PACKAGE = "app.graph.tools_pkg"


def _iter_modules(pkg_name: str):
    """
    Descubre los submódulos (archivos .py) dentro de `pkg_name`.
    - Usamos pkgutil para evitar tener que mantener una lista a mano.
    """
    pkg = importlib.import_module(pkg_name)
    for m in pkgutil.iter_modules(pkg.__path__, pkg.__name__ + "."):
        if not m.ispkg:  # sólo módulos, no subpaquetes
            yield m.name  # nombre completo (p.ej. "app.graph.tools_pkg.user_tools")




from typing import Any, Iterable, List, Dict, Set, Callable

def _has_flag_pred(flags: Any) -> Callable[[str], bool]:
    """
    Normaliza flags a un predicado has(flag)->bool.
    - Si flags es set/list/tuple: True si la flag está presente.
    - Si flags es dict: True si flags[flag] es truthy.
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
    return any(all(has_flag(flag) for flag in clause) for clause in dnf)

def _tool_name(tool: Any) -> str:
    """
    Extrae un nombre/ID amigable de la tool.
    Prioriza: tool.name -> tool.metadata['name'] -> clase -> repr corto.
    """
    for attr in ("name", "tool_name", "id"):
        if hasattr(tool, attr) and getattr(tool, attr):
            return str(getattr(tool, attr))
    meta = getattr(tool, "metadata", {}) or {}
    if isinstance(meta, dict) and meta.get("name"):
        return str(meta["name"])
    # fallback
    return getattr(tool, "__class__", type(tool)).__name__

def _tool_tags(t: Any) -> List[str]:
    # Soporta t.tags y metadata["tags"]
    tags = set()
    if hasattr(t, "tags") and getattr(t, "tags"):
        tags |= set(getattr(t, "tags"))
    meta = getattr(t, "metadata", {}) or {}
    if isinstance(meta.get("tags"), (list, tuple, set)):
        tags |= set(meta["tags"])
    return list(tags)

def _dedupe_tools(tools: List[Any]) -> List[Any]:
    out, seen = [], set()
    for t in tools:
        n = _tool_name(t)
        if n in seen:
            continue
        seen.add(n)
        out.append(t)
    return out


def classify_tools(built_list: Iterable[Any], flags: Any,logger):
    """
    Devuelve (permitidas, no_permitidas, obligadas) como listas de nombres/IDs.
    Reglas:
      - allow (DNF): si está vacío -> se asume permitido por defecto.
      - forbid (DNF): si se cumple -> NO permitida (tiene prioridad).
      - policies (DNF): si se cumple -> obligada.
    """
    has_flag = _has_flag_pred(flags)

    permitidas: List[str] = []
    no_permitidas: List[str] = []
    obligadas: List[str] = []

    for tool in built_list:
        meta = getattr(tool, "metadata", {}) or {}
        allow_dnf  = meta.get("allow", [])
        forbid_dnf = meta.get("forbid", [])
        policy_dnf = meta.get("policies", [])

        name = _tool_name(tool)

        is_forbid   = eval_dnf(forbid_dnf, has_flag) if forbid_dnf else False
        is_allowed  = eval_dnf(allow_dnf, has_flag) if allow_dnf else True
        is_required = eval_dnf(policy_dnf, has_flag) if policy_dnf else False

        if is_forbid:
            no_permitidas.append(tool)
            continue  # prioridad, no entra a permitidas ni obligadas

        if is_allowed:
            permitidas.append(tool)
            if is_required:
                obligadas.append(tool)
    vals = permitidas.values() if isinstance(permitidas, dict) else permitidas
    names = [getattr(t, "name", getattr(t, "__name__", type(t).__name__)) for t in vals]
    logger.info("Tools Permitidas: %s por los flags: %s", ", ".join(names), flags)
     
    
    return permitidas, no_permitidas, obligadas


def make_tools(
    *,
    db: Session,
    session_id: UUID,
    empresa_id: UUID,
    user_id: Optional[UUID],
    policy: Dict[str, Any],
    flags: Dict[str, Any],
    timezone: Optional[str] = None,
    logger: Optional[logging.Logger] = None,
    # Filtros opcionales:
    only_modules: Optional[List[str]] = None,   # p.ej. ["user_tools"] en tests
    allow_tags: Optional[List[str]] = None,     # p.ej. ["user","read"]
    deny_tags: Optional[List[str]] = None,      # p.ej. ["admin"]
) -> Tuple[List[Any], List[Any], List[Any]]:
    """
    Construye la lista final de tools:
      1) Crea un contexto (ctx) común con dependencias (db, ids, policy, etc.).
      2) Recorre todos los módulos en TOOLS_PACKAGE.
      3) Llama a build_tools(ctx) de cada módulo (si existe) para que devuelva List[Tool].
      4) Aplica filtros opcionales por nombre de módulo y por 'tags' de cada tool.

    Devuelve: List[Any] de herramientas compatibles con LangChain.
    """
    logger = logger or logging.getLogger(__name__)

    # Contexto compartido que pasamos a cada módulo build_tools(ctx)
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

    tools: List[Any] = []

    for mod_name in _iter_modules(TOOLS_PACKAGE):
        # Si se indicó only_modules, limitamos la carga a esos nombres de archivo (sin el path)
        if only_modules and mod_name.rsplit(".", 1)[-1] not in only_modules:
            continue

        mod = importlib.import_module(mod_name)

        # Convención: cada módulo que exporte tools define build_tools(ctx) -> List[Tool]
        if not hasattr(mod, "build_tools"):
            logger.debug("Módulo %s sin build_tools(ctx); se ignora.", mod_name)
            continue
        
        built = mod.build_tools(ctx)
        if not built:
            logger.debug("Módulo %s no devolvió tools.", mod_name)
            continue 
        
        built_list = built if isinstance(built, list) else [built]

        # Filtro por tags (si se solicitan)
        if allow or deny:
            filtered = []
            for t in built_list:
                ttags = set(_tool_tags(t))
                if allow and not (ttags & allow):
                    continue  # no cumple allow
                if deny and (ttags & deny):
                    continue  # cae en deny
                filtered.append(t)
            built_list = filtered

        # Clasificación por flags (tu lógica DNF interna)
        a, f, m = classify_tools(built_list, ctx["flags"], logger=logger)
        allowed_acc.extend(a)
        forbidden_acc.extend(f)
        mandatory_acc.extend(m)
        
    return allowed_acc, forbidden_acc, mandatory_acc

