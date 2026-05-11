from __future__ import annotations

from threading import Lock
from typing import TYPE_CHECKING, Any, Iterable, Optional

from app.core.config import settings
from app.utils.logger import logger

if TYPE_CHECKING:
    from langchain.callbacks.base import BaseCallbackHandler

try:
    from langfuse import Langfuse, get_client
    from langfuse.langchain import CallbackHandler as LangfuseCallbackHandler
except Exception:  # pragma: no cover - si la dependencia no está instalada
    Langfuse = None  # type: ignore[assignment]
    get_client = None  # type: ignore[assignment]
    LangfuseCallbackHandler = None  # type: ignore[assignment]


_INIT_LOCK = Lock()
_LANGFUSE_INITIALIZED = False
_LANGFUSE_IMPORT_WARNING_EMITTED = False
_LANGFUSE_INIT_ERROR_EMITTED = False


def _emit_import_warning_once() -> None:
    global _LANGFUSE_IMPORT_WARNING_EMITTED
    if _LANGFUSE_IMPORT_WARNING_EMITTED:
        return
    _LANGFUSE_IMPORT_WARNING_EMITTED = True
    logger.warning(
        "[langfuse] SDK no disponible. Instala la dependencia 'langfuse' para activar tracing."
    )


def _emit_init_error_once() -> None:
    global _LANGFUSE_INIT_ERROR_EMITTED
    if _LANGFUSE_INIT_ERROR_EMITTED:
        return
    _LANGFUSE_INIT_ERROR_EMITTED = True
    logger.exception("[langfuse] Error inicializando Langfuse")


def _sample_rate() -> float:
    try:
        return max(0.0, min(1.0, float(settings.LANGFUSE_SAMPLE_RATE)))
    except Exception:
        return 1.0


def is_langfuse_enabled() -> bool:
    return bool(settings.LANGFUSE_ENABLED and settings.LANGFUSE_TRACING_ENABLED)


def is_langfuse_configured() -> bool:
    return bool(
        is_langfuse_enabled()
        and settings.LANGFUSE_PUBLIC_KEY
        and settings.LANGFUSE_SECRET_KEY
    )


def init_langfuse() -> bool:
    global _LANGFUSE_INITIALIZED

    if _LANGFUSE_INITIALIZED:
        return True

    if not is_langfuse_configured():
        return False

    if Langfuse is None or LangfuseCallbackHandler is None:
        _emit_import_warning_once()
        return False

    with _INIT_LOCK:
        if _LANGFUSE_INITIALIZED:
            return True
        try:
            kwargs: dict[str, Any] = {
                "public_key": settings.LANGFUSE_PUBLIC_KEY,
                "secret_key": settings.LANGFUSE_SECRET_KEY,
                "sample_rate": _sample_rate(),
                "tracing_enabled": bool(settings.LANGFUSE_TRACING_ENABLED),
            }
            if settings.LANGFUSE_BASE_URL:
                kwargs["base_url"] = settings.LANGFUSE_BASE_URL
            if settings.LANGFUSE_TRACING_ENVIRONMENT:
                kwargs["environment"] = settings.LANGFUSE_TRACING_ENVIRONMENT

            client = Langfuse(**kwargs)
            auth_ok = None
            try:
                auth_ok = bool(client.auth_check())
            except Exception:
                logger.exception("[langfuse] Error ejecutando auth_check")
            _LANGFUSE_INITIALIZED = True
            logger.info(
                "[langfuse] initialized environment=%s sample_rate=%s auth_ok=%s",
                settings.LANGFUSE_TRACING_ENVIRONMENT or "default",
                _sample_rate(),
                auth_ok,
            )
            return True
        except Exception:
            _emit_init_error_once()
            return False


def get_langfuse_client():
    if not init_langfuse() or get_client is None:
        return None
    try:
        return get_client()
    except Exception:
        logger.exception("[langfuse] Error obteniendo cliente")
        return None


def shutdown_langfuse() -> None:
    client = get_langfuse_client()
    if client is None:
        return
    try:
        client.shutdown()
    except Exception:
        logger.exception("[langfuse] Error cerrando cliente")


def create_langfuse_handler() -> Optional[Any]:
    if not init_langfuse() or LangfuseCallbackHandler is None:
        return None
    try:
        return LangfuseCallbackHandler(public_key=settings.LANGFUSE_PUBLIC_KEY)
    except Exception:
        logger.exception("[langfuse] Error creando callback handler")
        return None


def merge_callbacks(*callback_groups: Optional[Iterable[Any]]) -> list[Any]:
    merged: list[Any] = []
    seen_ids: set[int] = set()
    for group in callback_groups:
        if not group:
            continue
        for callback in group:
            if callback is None:
                continue
            obj_id = id(callback)
            if obj_id in seen_ids:
                continue
            seen_ids.add(obj_id)
            merged.append(callback)
    return merged


def build_langfuse_metadata(
    *,
    session_id: Optional[str] = None,
    user_id: Optional[str] = None,
    tags: Optional[Iterable[str]] = None,
    metadata: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = dict(metadata or {})
    if session_id:
        payload["langfuse_session_id"] = str(session_id)
    if user_id:
        payload["langfuse_user_id"] = str(user_id)
    tag_list = [str(tag) for tag in (tags or []) if tag]
    if tag_list:
        payload["langfuse_tags"] = tag_list
    return payload


def build_langchain_config(
    *,
    callbacks: Optional[Iterable[Any]] = None,
    extra_callbacks: Optional[Iterable[Any]] = None,
    metadata: Optional[dict[str, Any]] = None,
    auto_langfuse: bool = False,
) -> dict[str, Any]:
    merged_callbacks = merge_callbacks(callbacks, extra_callbacks)
    if not merged_callbacks and auto_langfuse:
        merged_callbacks = merge_callbacks([create_langfuse_handler()])

    config: dict[str, Any] = {}
    if merged_callbacks:
        config["callbacks"] = merged_callbacks
    if metadata:
        config["metadata"] = dict(metadata)
    return config
