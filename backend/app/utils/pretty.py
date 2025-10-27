from __future__ import annotations

"""
Utilidades de serialización legible para logs.

- Convierte objetos (Pydantic v1/v2, dataclasses, SQLAlchemy, dict/list, etc.) a primitivos.
- Hace pretty-print JSON (indent=2, ensure_ascii=False).
- Trunca cadenas largas según settings.LOG_TRUNCATE_CHARS.
"""

import json
from dataclasses import is_dataclass, asdict
from typing import Any

try:
    # Evita import costoso si no usas SQLAlchemy
    from sqlalchemy.inspection import inspect as sa_inspect  # type: ignore
except Exception:  # pragma: no cover
    sa_inspect = None  # type: ignore

# Importamos settings para usar el truncado por defecto
from app.core.config import settings


# -----------------------------
# Serializadores auxiliares
# -----------------------------
def _try_pydantic(obj: Any):
    """
    Soporta Pydantic v2 (model_dump) y v1 (dict).
    """
    try:
        if hasattr(obj, "model_dump"):           # Pydantic v2
            return obj.model_dump()
        if hasattr(obj, "dict"):                  # Pydantic v1
            return obj.dict()
    except Exception:
        pass
    return None


def _try_sqlalchemy(obj: Any):
    """
    Serializa de forma segura un modelo SQLAlchemy sin disparar relaciones perezosas.
    Si SQLAlchemy no está disponible o el objeto no es mapeado, devuelve None.
    """
    if sa_inspect is None:
        return None
    try:
        insp = sa_inspect(obj)
        # Si no es un objeto mapeado, esto lanzará excepción
        attrs = getattr(insp, "attrs", None)
        if not attrs:
            return None
        data = {}
        for attr in attrs:
            name = getattr(attr, "key", None)
            if not name:
                continue
            try:
                data[name] = getattr(obj, name)
            except Exception:
                data[name] = "<unavailable>"
        return data
    except Exception:
        return None


def _to_primitive(obj: Any):
    """
    Convierte el objeto a tipos primitivos serializables JSON.
    """
    if obj is None:
        return None
    if isinstance(obj, (str, int, float, bool)):
        return obj
    if isinstance(obj, (list, tuple, set)):
        return [_to_primitive(x) for x in obj]
    if isinstance(obj, dict):
        return {str(k): _to_primitive(v) for k, v in obj.items()}
    if is_dataclass(obj):
        try:
            return _to_primitive(asdict(obj))
        except Exception:
            # fallback si asdict falla por campos problemáticos
            pass

    # Pydantic
    p = _try_pydantic(obj)
    if p is not None:
        return _to_primitive(p)

    # SQLAlchemy
    s = _try_sqlalchemy(obj)
    if s is not None:
        return _to_primitive(s)

    # Fallback final a str
    try:
        return str(obj)
    except Exception:
        return "<unserializable>"


# -----------------------------
# API pública
# -----------------------------
def pretty(
    data: Any,
    *,
    indent: int = 2,
    ensure_ascii: bool = False,
    truncate: int | None = None,
) -> str:
    """
    Devuelve una cadena legible de `data` (JSON pretty).
    - `truncate`: número máximo de caracteres; si None usa settings.LOG_TRUNCATE_CHARS (si >0).
    """
    if truncate is None:
        truncate = settings.LOG_TRUNCATE_CHARS or None  # 0 → None

    prim = _to_primitive(data)
    try:
        txt = json.dumps(prim, indent=indent, ensure_ascii=ensure_ascii)
    except Exception:
        txt = str(prim)

    if truncate and len(txt) > truncate:
        return txt[:truncate] + f"... [truncated {len(txt) - truncate} chars]"
    return txt
