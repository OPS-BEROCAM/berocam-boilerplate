# app/utils/logger.py
from __future__ import annotations
"""
Logger central con:
- Formato humano coloreado (colorlog) o JSON según settings.
- Deny-list de topics: settings.LOG_SILENCED_TOPICS (CSV/JSON/list/None).
- Pretty del MENSAJE: normaliza dicts, pydantic, dataclasses y cadenas que contengan JSON
  (incluidos envoltorios tipo <<TAG>> ... <</TAG>>), y lo imprime con indentación.
- Coloreado tipo "syntax highlight" del bloque JSON pretty usando pygments (si disponible),
  sin modificar la cabecera.
- Caso especial: msg con '%s' y uno o varios args → prefijo (msg sin %s) + bloques pretty de cada arg.
- Archivo rotativo opcional.
- Middleware: extra.single_line == True → siempre 1 línea (ignora pretty).
"""

import logging
import sys
import json
from logging.handlers import RotatingFileHandler
from typing import Any, Dict, Optional, Set, Iterable
from datetime import datetime
import dataclasses
from collections.abc import Mapping, Sequence

from app.core.config import settings
from app.utils.pretty import pretty

# -----------------------------
# Soporte opcional de colorlog
# -----------------------------
try:
    from colorlog import ColoredFormatter  # type: ignore
    _HAS_COLORLOG = True
except Exception:
    _HAS_COLORLOG = False

# -----------------------------
# Soporte opcional de pygments (color en bloque JSON)
# -----------------------------
try:
    from pygments import highlight  # type: ignore
    from pygments.lexers import JsonLexer  # type: ignore
    from pygments.formatters import TerminalFormatter  # type: ignore
    _HAS_PYGMENTS = True
except Exception:
    _HAS_PYGMENTS = False


# =========================
#   Constantes
# =========================
_STANDARD_RECORD_KEYS = {
    'name','msg','args','levelname','levelno','pathname','filename','module',
    'exc_info','exc_text','stack_info','lineno','funcName','created','msecs',
    'relativeCreated','thread','threadName','processName','process'
}
_LEVELS = {
    "CRITICAL": logging.CRITICAL,
    "ERROR": logging.ERROR,
    "WARNING": logging.WARNING,
    "WARN": logging.WARNING,
    "INFO": logging.INFO,
    "DEBUG": logging.DEBUG,
}
def _levelno(level: str) -> int:
    return _LEVELS.get(level.upper(), logging.INFO)


# =========================
#   Deny-list de topics
# =========================
def _parse_silenced_topics(v: Any) -> Set[str]:
    """
    Admite lista Python, JSON array o CSV en settings.LOG_SILENCED_TOPICS
    """
    if v is None:
        return set()
    if isinstance(v, (list, tuple, set)):
        return {str(x).strip() for x in v if str(x).strip()}
    if isinstance(v, str):
        s = v.strip()
        try:
            data = json.loads(s)
            if isinstance(data, list):
                return {str(x).strip() for x in data if str(x).strip()}
        except Exception:
            pass
        return {p.strip() for p in s.split(",") if p.strip()}
    return set()

_SILENCED: Set[str] = _parse_silenced_topics(getattr(settings, "LOG_SILENCED_TOPICS", None))

class TopicSilenceFilter(logging.Filter):
    """
    ÚNICA REGLA:
      - Si record.topic o record._topic ∈ settings.LOG_SILENCED_TOPICS → ocultar.
      - En cualquier otro caso → mostrar.
    """
    def filter(self, record: logging.LogRecord) -> bool:  # type: ignore[override]
        topic = getattr(record, "topic", None)
        if topic is None:
            topic = getattr(record, "_topic", None)  # compat anterior
        return not (topic is not None and str(topic) in _SILENCED)


# =========================
#   Normalización / Pretty
# =========================
def _strip_llm_markers(s: str) -> str:
    """Quita envoltorios tipo <<LLM_CTX>> ... <</LLM_CTX>> si están presentes."""
    s = s.strip()
    if s.startswith("<<") and ">>" in s and "<</" in s:
        lines = [ln for ln in s.splitlines()]
        while lines and lines[0].strip().startswith("<<"):
            lines.pop(0)
        while lines and lines[-1].strip().startswith("<</"):
            lines.pop()
        return "\n".join(lines).strip()
    return s

def _try_parse_json_str(s: str):
    """
    Intenta parsear una cadena como JSON. Si falla, intenta extraer un bloque JSON
    (primer '{'/'[' y último '}'/']') y parsearlo.
    Si no hay manera, devuelve la cadena original.
    """
    s = _strip_llm_markers(s).strip()

    # Intento directo
    try:
        return json.loads(s)
    except Exception:
        pass

    # Buscar sub-bloque JSON
    open_idx = None
    close_idx = None
    i1, j1 = s.find("{"), s.rfind("}")
    if i1 != -1 and j1 != -1 and j1 > i1:
        open_idx, close_idx = i1, j1
    else:
        i2, j2 = s.find("["), s.rfind("]")
        if i2 != -1 and j2 != -1 and j2 > i2:
            open_idx, close_idx = i2, j2

    if open_idx is not None and close_idx is not None:
        candidate = s[open_idx:close_idx+1].strip()
        try:
            return json.loads(candidate)
        except Exception:
            pass

    return s  # no parseable → tal cual

def _normalize(obj: Any, depth: int = 0, max_depth: int = 8) -> Any:
    """
    Normaliza recursivamente:
    - Dataclass → dict
    - Pydantic v2 → model_dump()
    - Mapping → dict normalizado
    - Sequence → lista normalizada (excepto str/bytes)
    - str → intenta parsear JSON (directo o sub-bloque), y normaliza el resultado
    - Otros → si JSON-izable, tal cual; si no, pretty(obj)
    """
    if depth > max_depth:
        return repr(obj)

    if dataclasses.is_dataclass(obj):
        return _normalize(dataclasses.asdict(obj), depth+1, max_depth)

    md = getattr(obj, "model_dump", None)
    if callable(md):
        try:
            return _normalize(md(), depth+1, max_depth)
        except Exception:
            pass

    if isinstance(obj, Mapping):
        out = {}
        for k, v in obj.items():
            out[str(k)] = _normalize(v, depth+1, max_depth)
        return out

    if isinstance(obj, Sequence) and not isinstance(obj, (str, bytes, bytearray)):
        return [_normalize(x, depth+1, max_depth) for x in obj]

    if isinstance(obj, str):
        parsed = _try_parse_json_str(obj)
        if parsed is obj:
            return obj
        return _normalize(parsed, depth+1, max_depth)

    try:
        json.dumps(obj)
        return obj
    except Exception:
        return pretty(obj, truncate=settings.LOG_TRUNCATE_CHARS)

def _json_str_block(obj: Any) -> str:
    """
    Devuelve el JSON indentado (texto) tras normalizar.
    No añade colores; el color se aplica luego si está habilitado.
    """
    norm = _normalize(obj)
    try:
        return json.dumps(norm, ensure_ascii=False, indent=2)
    except Exception:
        return pretty(norm, truncate=settings.LOG_TRUNCATE_CHARS)

def _colorize_json_block(text: str) -> str:
    """
    Aplica color al bloque JSON si:
      - LOG_PRETTY_COLOR no es False, y
      - pygments está disponible.
    La cabecera NO se colorea aquí: solo el bloque JSON.
    """
    use_color = getattr(settings, "LOG_PRETTY_COLOR", True)
    if not use_color or not _HAS_PYGMENTS:
        return text
    try:
        return highlight(text, JsonLexer(), TerminalFormatter())
    except Exception:
        return text

def _pretty_block(obj: Any) -> str:
    return _colorize_json_block(_json_str_block(obj))

def _maybe_pretty_message(record: logging.LogRecord) -> Optional[str]:
    """
    Si extra.pretty == True, devuelve el JSON bonito del MENSAJE (tras normalizar).
    - Si msg es string y usas '%s', se gestiona en el caso especial de placeholder(s).
    """
    if not getattr(record, "pretty", False):
        return None
    msg = record.msg
    if isinstance(msg, (str, bytes)):
        return None
    try:
        return _pretty_block(msg)
    except Exception:
        return None

def _render_pretty_placeholders(prefix_msg: str, args: Iterable[Any]) -> str:
    """
    Dado un mensaje con placeholders '%s' y N args:
      - 'prefix' = msg sin todos los '%s' (espacios finales recortados).
      - Devuelve 'prefix' + '\n' + pretty(arg1) + ('\n' + pretty(arg2)) + ...
    """
    prefix = prefix_msg.replace("%s", "").rstrip()
    blocks = []
    for a in args:
        blocks.append(_pretty_block(a))
    body = "\n".join(blocks) if blocks else ""
    return f"{prefix}\n{body}" if prefix else body


# =========================
#   FORMATTERS
# =========================
class HumanFormatter(logging.Formatter):
    """
    Formato legible:
    YYYY-mm-dd HH:MM:SS [LEVEL] logger.name: Mensaje
    Reglas:
      - single_line=True → ignora pretty.
      - pretty=True:
          * Caso especial: msg con '%s' y uno o varios args → prefijo + bloques pretty.
          * Caso general: si el MENSAJE es JSON-izable → bloque JSON (no extras).
    """
    def format(self, record: logging.LogRecord) -> str:
        ts = datetime.fromtimestamp(record.created).strftime("%Y-%m-%d %H:%M:%S")
        head = f"{ts} [{record.levelname}] {record.name}: "

        # 1) Línea única forzada (middleware u otros)
        if getattr(record, "single_line", False):
            return f"{head}{record.getMessage()}"

        # 2) Caso especial: pretty + '%s' con args (>=1) → prefijo + bloques pretty
        if getattr(record, "pretty", False) and isinstance(record.msg, str) and record.args and "%s" in record.msg:
            composed = _render_pretty_placeholders(record.msg, record.args if isinstance(record.args, tuple) else [record.args])
            return f"{head}{composed}"

        # 3) Caso general pretty sobre el MENSAJE
        prettified = _maybe_pretty_message(record)
        if prettified:
            return f"{head}\n{prettified}"

        # 4) Normal
        return f"{head}{record.getMessage()}"


class JsonFormatter(logging.Formatter):
    """
    Formato JSON. Si pretty=True y msg es dict/list → 'message' como objeto.
    Si pretty=True y patrón %s con N args → 'message' será el prefijo (msg sin %s)
    y 'data' será una lista con cada arg normalizado (si N==1, 'data' será un solo objeto).
    """
    def format(self, record: logging.LogRecord) -> str:
        payload: Dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created).isoformat(),
            "level": record.levelname,
            "logger": record.name,
        }

        if getattr(record, "single_line", False):
            payload["message"] = record.getMessage()
            if record.exc_info:
                payload["exc_info"] = self.formatException(record.exc_info)
            return json.dumps(payload, ensure_ascii=False)

        if getattr(record, "pretty", False) and isinstance(record.msg, str) and record.args and "%s" in record.msg:
            prefix = record.msg.replace("%s", "").rstrip()
            payload["message"] = prefix
            args = record.args if isinstance(record.args, tuple) else (record.args,)
            try:
                normalized = [_normalize(a) for a in args]
                payload["data"] = normalized[0] if len(normalized) == 1 else normalized
            except Exception:
                payload["data"] = [pretty(a, truncate=settings.LOG_TRUNCATE_CHARS) for a in args]
        else:
            prettified = _maybe_pretty_message(record)
            if prettified and isinstance(record.msg, (dict, list)):
                payload["message"] = _normalize(record.msg)
            else:
                payload["message"] = record.getMessage()

        if record.exc_info:
            payload["exc_info"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def _color_formatter() -> logging.Formatter:
    # Si estás en modo JSON global, el handler ya usa JsonFormatter fuera de aquí.
    if settings.LOG_JSON:
        return HumanFormatter()

    DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

    # Activar ANSI en Windows (inofensivo en Linux/macOS)
    try:
        import colorama  # type: ignore
        colorama.just_fix_windows_console()
    except Exception:
        pass

    # Si hay colorlog y quieres color, usa ColoredFormatter como base
    if settings.LOG_COLOR and _HAS_COLORLOG:
        from colorlog import ColoredFormatter  # type: ignore
        LOG_FORMAT_FULL   = "%(asctime)s [%(log_color)s%(levelname)s%(reset)s] %(name)s: %(message)s"
        LOG_FORMAT_HEADER = "%(asctime)s [%(log_color)s%(levelname)s%(reset)s] %(name)s:"  # <- SIN %(message)s

        log_colors = {
            "DEBUG": "cyan",
            "INFO": "green",
            "WARNING": "yellow",
            "ERROR": "red",
            "CRITICAL": "bold_red",
        }

        base_full   = ColoredFormatter(LOG_FORMAT_FULL,   datefmt=DATE_FORMAT, log_colors=log_colors, style="%")
        base_header = ColoredFormatter(LOG_FORMAT_HEADER, datefmt=DATE_FORMAT, log_colors=log_colors, style="%")

        class _ColorWithPretty(logging.Formatter):
            """
            Mantiene la CABECERA coloreada de colorlog y, cuando hay pretty,
            NO imprime el mensaje plano: usa cabecera sola + bloques pretty.
            """
            def format(self, record: logging.LogRecord) -> str:
                # 1) single_line → respetar salida directa completa
                if getattr(record, "single_line", False):
                    return base_full.format(record)

                has_pretty = bool(getattr(record, "pretty", False))

                # 2) pretty + '%s' con args (>=1) → prefijo + bloques pretty
                if has_pretty and isinstance(record.msg, str) and record.args and "%s" in record.msg:
                    head = base_header.format(record)  # cabecera con color, SIN mensaje
                    composed = _render_pretty_placeholders(
                        record.msg,
                        record.args if isinstance(record.args, tuple) else [record.args]
                    )
                    return f"{head} {composed}"

                # 3) pretty general (msg es objeto) → cabecera coloreada + bloque pretty
                prettified = _maybe_pretty_message(record)
                if prettified:
                    head = base_header.format(record)  # cabecera con color, SIN mensaje
                    return f"{head}\n{prettified}"

                # 4) sin pretty → salida normal coloreada (incluye %(message)s)
                return base_full.format(record)

        return _ColorWithPretty()

    # Fallback sin colorlog
    return HumanFormatter()


# =========================
#   SETUP
# =========================
def _build_console_handler() -> logging.Handler:
    h = logging.StreamHandler(sys.stdout)
    h.setLevel(_levelno(settings.LOG_LEVEL))
    h.addFilter(TopicSilenceFilter())  # ← deny-list de topics
    if settings.LOG_JSON:
        h.setFormatter(JsonFormatter())
    else:
        h.setFormatter(_color_formatter())
    return h


def _build_file_handler() -> Optional[logging.Handler]:
    if not settings.LOG_FILE:
        return None
    h = RotatingFileHandler(
        filename=settings.LOG_FILE,
        maxBytes=settings.LOG_MAX_BYTES,
        backupCount=settings.LOG_BACKUPS,
        encoding="utf-8",
    )
    h.setLevel(_levelno(settings.LOG_LEVEL))
    h.addFilter(TopicSilenceFilter())  # ← deny-list también en fichero
    h.setFormatter(JsonFormatter() if settings.LOG_JSON else HumanFormatter())
    return h


def _ensure_logger() -> logging.Logger:
    """
    Configura un logger 'app' independiente (no usa root).
    """
    logger = logging.getLogger("app")
    logger.setLevel(_levelno(settings.LOG_LEVEL))

    if not logger.handlers:
        logger.addHandler(_build_console_handler())
        fh = _build_file_handler()
        if fh:
            logger.addHandler(fh)
        logger.propagate = False  # evita duplicados con root
    return logger


logger = _ensure_logger()


def reload_logger() -> None:
    """
    Reconfigura handlers si cambian settings en runtime.
    """
    global logger, _SILENCED
    logger.setLevel(_levelno(settings.LOG_LEVEL))

    for h in list(logger.handlers):
        try:
            logger.removeHandler(h)
            h.close()
        except Exception:
            pass

    # Recalcular deny-list desde settings (por si cambió)
    _SILENCED = _parse_silenced_topics(getattr(settings, "LOG_SILENCED_TOPICS", None))

    logger.addHandler(_build_console_handler())
    fh = _build_file_handler()
    if fh:
        logger.addHandler(fh)
    logger.propagate = False


# =========================
#   (Compat) TOPICS antiguos
# =========================
def set_topic(topic: str, enabled: bool) -> None:
    # Sin efecto (filtrado global por deny-list)
    pass

def is_enabled(topic: str) -> bool:
    # visible si no está silenciado
    return str(topic) not in _SILENCED

def _fmt_topic(topic: str, msg: str) -> str:
    return f"[{topic}] {msg}"

def log(topic: str, data: Any, level: str = "info") -> None:
    if not is_enabled(topic):
        return
    txt = pretty(data, truncate=settings.LOG_TRUNCATE_CHARS)
    logger.log(_levelno(level), _fmt_topic(topic, txt))

def log_json(topic: str, data: Any, level: str = "info") -> None:
    if not is_enabled(topic):
        return
    try:
        txt = json.dumps(data, ensure_ascii=False, indent=2)
    except Exception:
        txt = pretty(data, truncate=settings.LOG_TRUNCATE_CHARS)
    logger.log(_levelno(level), _fmt_topic(topic, txt))

def log_text(topic: str, text: str, level: str = "info") -> None:
    if not is_enabled(topic):
        return
    logger.log(_levelno(level), _fmt_topic(topic, text))

def log_tools(data: Any, level: str = "info") -> None:      log("tools", data, level)
def log_llm(data: Any, level: str = "info") -> None:        log("llm", data, level)
def log_ctx(data: Any, level: str = "debug") -> None:       log("ctx", data, level)
def log_ctx_full(data: Any, level: str = "debug") -> None:  log("ctx_full", data, level)
def log_cost(data: Any, level: str = "info") -> None:       log("cost", data, level)
def log_catalog(data: Any, level: str = "info") -> None:    log("catalog", data, level)
def log_access(data: Any, level: str = "info") -> None:     log("access", data, level)
