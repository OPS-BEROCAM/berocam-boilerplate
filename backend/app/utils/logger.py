from __future__ import annotations
"""
Logger central con:
- Formato humano coloreado (colorlog) o JSON según settings.
- Deny-list de topics: settings.LOG_SILENCED_TOPICS (CSV/JSON/list/None).
- Pretty del MENSAJE: normaliza dicts, pydantic, dataclasses y cadenas que contengan JSON
  (incluidos envoltorios tipo <<TAG>> ... <</TAG>>), y lo imprime con indentación.
- Coloreado tipo "syntax highlight" del bloque JSON pretty usando pygments (si disponible),
  sin modificar la cabecera. ***Usa Terminal256Formatter con estilo de alto contraste***.
- Caso especial: msg con '%s' y uno o varios args → prefijo (msg sin primer %s) + bloques
  pretty de cada arg subsiguiente, intercalando texto literal y bloques.
- Archivo rotativo opcional.
- Middleware: extra.single_line == True → siempre 1 línea (ignora pretty).
- Si LOG_TRUNCATE_CHARS = 0 o None → no se recortan cadenas largas.

Cambios 2025-11-01:
- Sustituido TerminalFormatter por Terminal256Formatter (Pygments) para mayor contraste.
- Añadidos settings LOG_DARK_BG (bool) y LOG_PYGMENTS_STYLE (str) para forzar estilo.
- Helper _pygments_style_for_contrast() para elegir monokai/xcode por defecto.

Cambios 2025-11-12:
- Ajustado _render_pretty_placeholders para:
    * Primer %s → inline (prefijo).
    * Siguientes %s → cada uno en bloque pretty en línea nueva, respetando el literal
      intermedio (p.ej. "VALORA 1", "VALOR2", etc.).

Cambios 2025-11-16:
- Si NO hay settings.LOG_FILE → logging solo por consola y SIN colores ANSI
  (ni colorlog ni pygments). Ideal para Azure/App Service/Container Apps.
"""

import logging
import sys
import json
import ast
import os
from contextvars import ContextVar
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
    from pygments.formatters import Terminal256Formatter  # type: ignore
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


def _has_log_file() -> bool:
    """
    Helper central:
    - True  si settings.LOG_FILE viene informado y no es cadena vacía.
    - False si no existe o es falsy.

    Regla de negocio:
      - Si NO hay LOG_FILE → solo consola y sin colores ANSI.
      - Si SÍ hay LOG_FILE → se permiten colores/pygments y file handler.
    """
    return bool(getattr(settings, "LOG_FILE", None))


def _has_prompts_log_file() -> bool:
    return bool(_prompts_log_file())


def _prompts_log_file() -> Optional[str]:
    custom = getattr(settings, "LOG_PROMPTS_FILE", None)
    if custom:
        return custom
    log_file = getattr(settings, "LOG_FILE", None)
    if not log_file:
        return None
    base = os.path.basename(log_file)
    base_dir = os.path.dirname(log_file)
    return os.path.join(base_dir, "prompts", base)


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


class PromptOnlyFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:  # type: ignore[override]
        return bool(getattr(record, "prompt_log", False))


class ExcludePromptFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:  # type: ignore[override]
        return not bool(getattr(record, "prompt_log", False))


TRACE_ID_VAR: ContextVar[Optional[str]] = ContextVar("trace_id", default=None)


def set_trace_id(trace_id: Optional[str]) -> None:
    TRACE_ID_VAR.set(trace_id)


def get_trace_id() -> Optional[str]:
    return TRACE_ID_VAR.get()


class TraceIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:  # type: ignore[override]
        if getattr(record, "trace_id", None):
            return True
        trace_id = TRACE_ID_VAR.get()
        if trace_id:
            record.trace_id = trace_id
        return True


# =========================
#   Helper para truncado
# =========================

def _truncate_len() -> int | None:
    """
    Interpreta settings.LOG_TRUNCATE_CHARS:
    - ausente / None / "" / 0 / "0" / <=0  => sin truncar (None)
    - >0                                    => truncar a ese número de caracteres
    """
    # Desactivamos truncado siempre para evitar perder información en pretty logs
    return None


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
    Si no hay manera, intenta ast.literal_eval para dict/list con comillas simples.
    Si no hay manera, devuelve la cadena original.
    """
    s = _strip_llm_markers(s).strip()

    try:
        return json.loads(s)
    except Exception:
        pass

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
            # último intento: literal_eval por si lleva comillas simples
            try:
                val = ast.literal_eval(candidate)
                return val
            except Exception:
                pass

    # intento final con literal_eval del texto completo
    try:
        val = ast.literal_eval(s)
        return val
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
        return pretty(obj, truncate=_truncate_len())


def _json_str_block(obj: Any) -> str:
    norm = _normalize(obj)
    try:
        return json.dumps(norm, ensure_ascii=False, indent=2)
    except Exception:
        return pretty(norm, truncate=_truncate_len())


# =========================
#   High-contrast JSON color (Pygments 256c)
# =========================

def _pygments_style_for_contrast() -> str:
    """
    Devuelve un estilo con alto contraste según la preferencia/entorno.
    Puedes sobrescribir con settings.LOG_PYGMENTS_STYLE.
    Sugerencias:
      - Fondo oscuro:  'monokai' (muy legible)
      - Fondo claro:   'xcode' o 'paraiso-light'
    """
    style = getattr(settings, "LOG_PYGMENTS_STYLE", None)
    if isinstance(style, str) and style.strip():
        return style.strip()
    dark_bg = getattr(settings, "LOG_DARK_BG", True)
    return "monokai" if dark_bg else "xcode"


def _colorize_json_block(text: str) -> str:
    """
    Aplica color al bloque JSON solo si:
      - LOG_PRETTY_COLOR=True
      - HAY LOG_FILE (modo local/enriquecido)
      - y pygments está disponible.

    Si NO hay LOG_FILE → siempre texto plano (sin ANSI).
    """
    use_color = bool(getattr(settings, "LOG_PRETTY_COLOR", True) and _has_log_file())
    if not use_color or not _HAS_PYGMENTS:
        return text
    try:
        style = _pygments_style_for_contrast()
        fmt = Terminal256Formatter(style=style)
        return highlight(text, JsonLexer(), fmt)
    except Exception:
        return text


def _pretty_block(obj: Any) -> str:
    return _colorize_json_block(_json_str_block(obj))


# Para errores, envolvemos el bloque entero en rojo brillante para máximo contraste.
def _maybe_pretty_message(record: logging.LogRecord) -> Optional[str]:
    if not getattr(record, "pretty", False):
        return None
    msg = record.msg
    if isinstance(msg, (str, bytes)):
        return None
    try:
        return _pretty_block(msg)
    except Exception:
        return None


def _render_pretty_placeholders(msg_template: str, args_iter: Iterable[Any]) -> str:
    """
    Renderiza mensajes con placeholders '%s' de forma especial para pretty.

    Reglas:
      - El PRIMER '%s' se sustituye inline (prefijo), sin pretty.
      - Cada '%s' subsiguiente genera un bloque pretty en una nueva línea,
        manteniendo el literal intermedio.

    Ejemplo:
      msg   = "%s VALORA 1 %s  VALOR2 %s"
      args  = (prefix, valor1, valor2)

      → "prefix VALORA 1
         <pretty(valor1)>
         VALOR2
         <pretty(valor2)>"
    """
    args = list(args_iter)
    if not args:
        # Sin args → devolvemos el template sin %s (por coherencia con diseño previo)
        return msg_template.replace("%s", "").rstrip()

    parts = msg_template.split("%s")
    out: list[str] = []
    n_args = len(args)

    for idx, literal in enumerate(parts):
        out.append(literal)

        if idx < n_args:
            val = args[idx]
            if idx == 0:
                out.append(str(val))
            else:
                out.append("\n")
                out.append(_pretty_block(val))

    return "".join(out).rstrip()


# =========================
#   FORMATTERS
# =========================

class HumanFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        ts = datetime.fromtimestamp(record.created).strftime("%Y-%m-%d %H:%M:%S")
        trace_id = getattr(record, "trace_id", None)
        trace_txt = f" [trace_id={trace_id}]" if trace_id else ""
        head = f"{ts} [{record.levelname}] {record.name}{trace_txt}: "

        if getattr(record, "single_line", False):
            return f"{head}{record.getMessage()}"

        if getattr(record, "force_multiline", False) and isinstance(record.msg, str):
            return f"{head}\n{record.getMessage()}"

        if getattr(record, "pretty", False) and isinstance(record.msg, str) and record.args and "%s" in record.msg:
            composed = _render_pretty_placeholders(
                record.msg,
                record.args if isinstance(record.args, tuple) else [record.args]
            )
            return f"{head}{composed}"

        if getattr(record, "pretty", False):
            # Dict/list → bloque pretty recursivo con indentación
            if isinstance(record.msg, (dict, list)):
                return f"{head}\n{_pretty_block(record.msg)}"

            msg_txt = record.getMessage()
            if isinstance(record.msg, str):
                # Normaliza literales de salto de línea
                msg_txt = (
                    msg_txt.replace("\\r\\n", "\n")
                    .replace("\\n", "\n")
                    .replace("\\r", "\n")
                )
                return f"{head}\n{msg_txt}"
            prettified = _maybe_pretty_message(record)
            if prettified:
                return f"{head}\n{prettified}"

        prettified = _maybe_pretty_message(record)
        if prettified:
            return f"{head}\n{prettified}"

        return f"{head}{record.getMessage()}"


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: Dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created).isoformat(),
            "level": record.levelname,
            "logger": record.name,
        }
        if getattr(record, "trace_id", None):
            payload["trace_id"] = record.trace_id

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
                payload["data"] = [pretty(a, truncate=_truncate_len()) for a in args]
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
    """
    Selector de formatter para consola.

    Reglas:
      - Si LOG_JSON=True → JsonFormatter (sin colores ANSI).
      - Si NO hay LOG_FILE → HumanFormatter plano (sin colorlog).
      - Solo si HAY LOG_FILE y LOG_COLOR=True y hay colorlog → formatter coloreado.
    """
    if getattr(settings, "LOG_JSON", False):
        return HumanFormatter()

    DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

    # Regla clave: sin LOG_FILE → solo texto plano, sin color ANSI
    if not _has_log_file():
        return HumanFormatter()

    # A partir de aquí, solo si hay LOG_FILE (modo "local enriquecido")
    try:
        import colorama  # type: ignore
        colorama.just_fix_windows_console()
    except Exception:
        pass

    if getattr(settings, "LOG_COLOR", True) and _HAS_COLORLOG:
        LOG_FORMAT_FULL   = "%(asctime)s [%(log_color)s%(levelname)s%(reset)s] %(name)s: %(message)s"
        LOG_FORMAT_HEADER = "%(asctime)s [%(log_color)s%(levelname)s%(reset)s] %(name)s:"

        log_colors = {
            "DEBUG":    "bold_white",
            "INFO":     "bold_cyan",
            "WARNING":  "bold_yellow",
            "ERROR":    "bold_red",
            "CRITICAL": "bold_white,bg_red",
        }

        base_full   = ColoredFormatter(LOG_FORMAT_FULL,   datefmt=DATE_FORMAT, log_colors=log_colors, style="%")
        base_header = ColoredFormatter(LOG_FORMAT_HEADER, datefmt=DATE_FORMAT, log_colors=log_colors, style="%")

        class _ColorWithPretty(logging.Formatter):
            def format(self, record: logging.LogRecord) -> str:
                if getattr(record, "single_line", False):
                    return base_full.format(record)

                if getattr(record, "force_multiline", False) and isinstance(record.msg, str):
                    head = base_header.format(record)
                    return f"{head}\n{record.getMessage()}"

                if getattr(record, "pretty", False) and isinstance(record.msg, str) and record.args and "%s" in record.msg:
                    head = base_header.format(record)
                    composed = _render_pretty_placeholders(
                        record.msg,
                        record.args if isinstance(record.args, tuple) else [record.args]
                    )
                    return f"{head} {composed}"

                if getattr(record, "pretty", False):
                    # Dict/list → bloque pretty recursivo con indentación
                    if isinstance(record.msg, (dict, list)):
                        head = base_header.format(record)
                        return f"{head}\n{_pretty_block(record.msg)}"

                    head = base_header.format(record)
                    if isinstance(record.msg, str):
                        txt = (
                            record.getMessage()
                            .replace("\\r\\n", "\n")
                            .replace("\\n", "\n")
                            .replace("\\r", "\n")
                        )
                        return f"{head}\n{txt}"
                    prettified = _maybe_pretty_message(record)
                    if prettified:
                        return f"{head}\n{prettified}"

                prettified = _maybe_pretty_message(record)
                if prettified:
                    head = base_header.format(record)
                    return f"{head}\n{prettified}"

                return base_full.format(record)

        return _ColorWithPretty()

    # Fallback: texto plano
    return HumanFormatter()


# =========================
#   SETUP
# =========================

def _build_console_handler() -> logging.Handler:
    h = logging.StreamHandler(sys.stdout)
    h.setLevel(_levelno(getattr(settings, "LOG_LEVEL", "INFO")))
    h.addFilter(TopicSilenceFilter())
    h.addFilter(TraceIdFilter())
    if _has_prompts_log_file():
        h.addFilter(ExcludePromptFilter())
    if getattr(settings, "LOG_JSON", False):
        h.setFormatter(JsonFormatter())
    else:
        h.setFormatter(_color_formatter())
    return h


def _build_file_handler() -> Optional[logging.Handler]:
    """
    Solo se crea si settings.LOG_FILE viene informado.
    En Azure / contenedores sin LOG_FILE → None (sin handler de fichero).
    """
    log_file = getattr(settings, "LOG_FILE", None)
    if not log_file:
        return None

    h = RotatingFileHandler(
        filename=log_file,
        maxBytes=getattr(settings, "LOG_MAX_BYTES", 5_000_000),
        backupCount=getattr(settings, "LOG_BACKUPS", 3),
        encoding="utf-8",
    )
    h.setLevel(_levelno(getattr(settings, "LOG_LEVEL", "INFO")))
    h.addFilter(TopicSilenceFilter())
    h.addFilter(TraceIdFilter())
    if _has_prompts_log_file():
        h.addFilter(ExcludePromptFilter())
    h.setFormatter(JsonFormatter() if getattr(settings, "LOG_JSON", False) else HumanFormatter())
    return h


def _build_prompts_file_handler() -> Optional[logging.Handler]:
    log_file = _prompts_log_file()
    if not log_file:
        return None

    os.makedirs(os.path.dirname(log_file), exist_ok=True)
    h = RotatingFileHandler(
        filename=log_file,
        maxBytes=getattr(settings, "LOG_MAX_BYTES", 5_000_000),
        backupCount=getattr(settings, "LOG_BACKUPS", 3),
        encoding="utf-8",
    )
    h.setLevel(_levelno(getattr(settings, "LOG_LEVEL", "INFO")))
    h.addFilter(TopicSilenceFilter())
    h.addFilter(TraceIdFilter())
    h.addFilter(PromptOnlyFilter())
    h.setFormatter(JsonFormatter() if getattr(settings, "LOG_JSON", False) else HumanFormatter())
    return h


def _configure_noisy_loggers() -> None:
    """
    Reduce ruido de librerías externas en nivel INFO.
    Mantiene WARNING/ERROR para no ocultar problemas reales.
    """
    noisy_names = (
        "azure.core.pipeline.policies.http_logging_policy",
        "azure.storage",
        "urllib3.connectionpool",
    )
    for name in noisy_names:
        ext_logger = logging.getLogger(name)
        ext_logger.setLevel(logging.WARNING)


def _ensure_logger() -> logging.Logger:
    logger = logging.getLogger("app")
    logger.setLevel(_levelno(getattr(settings, "LOG_LEVEL", "INFO")))
    _configure_noisy_loggers()

    if not logger.handlers:
        logger.addHandler(_build_console_handler())
        fh = _build_file_handler()
        if fh:
            logger.addHandler(fh)
        ph = _build_prompts_file_handler()
        if ph:
            logger.addHandler(ph)
        logger.propagate = False
    return logger


logger = _ensure_logger()


def reload_logger() -> None:
    """
    Recarga configuración del logger (por si cambian settings en runtime):
      - Recrea handlers de consola y fichero según LOG_FILE/LOG_LEVEL/etc.
      - Recalcula la deny-list de topics.
    """
    global logger, _SILENCED
    logger.setLevel(_levelno(getattr(settings, "LOG_LEVEL", "INFO")))

    for h in list(logger.handlers):
        try:
            logger.removeHandler(h)
            h.close()
        except Exception:
            pass

    _SILENCED = _parse_silenced_topics(getattr(settings, "LOG_SILENCED_TOPICS", None))
    _configure_noisy_loggers()

    logger.addHandler(_build_console_handler())
    fh = _build_file_handler()
    if fh:
        logger.addHandler(fh)
    ph = _build_prompts_file_handler()
    if ph:
        logger.addHandler(ph)
    logger.propagate = False


# =========================
#   (Compat) TOPICS antiguos
# =========================

def set_topic(topic: str, enabled: bool) -> None:
    pass


def is_enabled(topic: str) -> bool:
    return str(topic) not in _SILENCED


def _fmt_topic(topic: str, msg: str) -> str:
    return f"[{topic}] {msg}"


def log(topic: str, data: Any, level: str = "info") -> None:
    if not is_enabled(topic):
        return
    txt = pretty(data, truncate=_truncate_len())
    logger.log(_levelno(level), _fmt_topic(topic, txt))


def log_json(topic: str, data: Any, level: str = "info") -> None:
    if not is_enabled(topic):
        return
    try:
        txt = json.dumps(data, ensure_ascii=False, indent=2)
    except Exception:
        txt = pretty(data, truncate=_truncate_len())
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
