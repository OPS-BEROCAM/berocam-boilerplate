from __future__ import annotations

from datetime import datetime
from typing import Any, Set
from zoneinfo import ZoneInfo

UTC = ZoneInfo("UTC")


def to_utc(dt: datetime | None, tz_name: str) -> datetime | None:
    """
    Convierte un datetime (naive o con tz) a UTC naive usando la zona indicada.
    Si falla la zona, devuelve el mismo datetime sin tzinfo.
    """
    if dt is None:
        return None
    try:
        if dt.tzinfo:
            return dt.astimezone(UTC).replace(tzinfo=None)
        return dt.replace(tzinfo=ZoneInfo(tz_name)).astimezone(UTC).replace(tzinfo=None)
    except Exception:
        return dt.replace(tzinfo=None)


def to_tz_naive(dt: datetime | None, tz_name: str) -> datetime | None:
    """
    Convierte un datetime UTC (naive o aware) a la zona indicada y devuelve naive.
    """
    if dt is None:
        return None
    try:
        base = dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)
        local = base.astimezone(ZoneInfo(tz_name))
    except Exception:
        local = dt if dt.tzinfo else dt.replace(tzinfo=None)
    return local.replace(tzinfo=None)


def _try_parse_iso(dt_str: str) -> datetime | None:
    try:
        return datetime.fromisoformat(dt_str.replace("Z", "+00:00"))
    except Exception:
        return None


def convert_datetimes(obj: Any, tz_name: str, _seen: Set[int] | None = None) -> Any:
    """
    Devuelve una copia del objeto con todos los datetime convertidos a la zona dada (naive).
    Soporta dicts, listas, strings ISO y modelos SQLAlchemy (sólo columnas).
    Evita ciclos recursivos con _seen.
    """
    if _seen is None:
        _seen = set()
    oid = id(obj)
    if oid in _seen:
        return obj
    _seen.add(oid)

    if isinstance(obj, datetime):
        return to_tz_naive(obj, tz_name)
    if isinstance(obj, str):
        parsed = _try_parse_iso(obj)
        return to_tz_naive(parsed, tz_name).isoformat() if parsed else obj
    if isinstance(obj, list):
        return [convert_datetimes(x, tz_name, _seen) for x in obj]
    if isinstance(obj, tuple):
        return tuple(convert_datetimes(x, tz_name, _seen) for x in obj)
    if isinstance(obj, set):
        return {convert_datetimes(x, tz_name, _seen) for x in obj}
    if isinstance(obj, dict):
        return {k: convert_datetimes(v, tz_name, _seen) for k, v in obj.items()}

    # SQLAlchemy model: sólo columnas para evitar ciclos en relaciones
    if hasattr(obj, "__mapper__"):
        try:
            for col in obj.__mapper__.column_attrs:
                key = col.key
                val = getattr(obj, key, None)
                conv = convert_datetimes(val, tz_name, _seen)
                setattr(obj, key, conv)
        except Exception:
            pass
        return obj
    return obj
