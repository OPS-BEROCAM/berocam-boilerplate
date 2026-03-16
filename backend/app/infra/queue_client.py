from __future__ import annotations

import json
import logging
from typing import Any

from app.core.config import settings

logger = logging.getLogger(__name__)


def _build_queue_client():
    try:
        from azure.storage.queue import QueueClient
    except Exception as exc:
        raise RuntimeError("Falta dependencia azure-storage-queue para usar la cola de Azure") from exc

    queue_url = settings.AZURE_QUEUE_URL
    if queue_url:
        if settings.AZURE_STORAGE_KEY:
            return QueueClient.from_queue_url(queue_url=queue_url, credential=settings.AZURE_STORAGE_KEY)
        return QueueClient.from_queue_url(queue_url=queue_url)

    account = settings.AZURE_STORAGE_ACCOUNT
    queue_name = settings.AZURE_QUEUE_NAME
    if account and queue_name:
        account_url = f"https://{account}.queue.core.windows.net"
        if settings.AZURE_STORAGE_KEY:
            return QueueClient(account_url=account_url, queue_name=queue_name, credential=settings.AZURE_STORAGE_KEY)
        if settings.AZURE_STORAGE_CONECTION:
            return QueueClient.from_connection_string(
                conn_str=settings.AZURE_STORAGE_CONECTION,
                queue_name=queue_name,
            )
        raise RuntimeError("Falta AZURE_STORAGE_KEY o AZURE_STORAGE_CONECTION para autenticar Azure Queue")

    raise RuntimeError(
        "Config de cola incompleta: define AZURE_QUEUE_URL o AZURE_STORAGE_ACCOUNT + AZURE_QUEUE_NAME"
    )


def _send_message(payload: dict[str, Any]) -> None:
    body = json.dumps(payload, ensure_ascii=False)
    queue_client = _build_queue_client()
    queue_client.send_message(body)


def enqueue_job_message(payload: dict[str, Any]) -> None:
    _send_message(payload)


def enqueue_wakeup(payload: dict[str, Any]) -> None:
    """
    Encola una señal de wakeup en modo best-effort.
    Cualquier excepción se registra y no se propaga.
    """
    try:
        _send_message(payload)
    except Exception:
        logger.exception("No se pudo encolar señal wakeup para procesamiento de chat")


def dequeue_wakeup_messages(
    *,
    max_messages: int = 1,
    visibility_timeout: int = 30,
) -> list[dict[str, Any]]:
    """
    Recibe mensajes de la cola (sin borrarlos).
    Devuelve envoltorios con `message_id`, `pop_receipt` y `payload`.
    """
    queue_client = _build_queue_client()
    safe_max = min(max(int(max_messages), 1), 32)
    safe_visibility = max(int(visibility_timeout), 1)

    out: list[dict[str, Any]] = []
    for msg in queue_client.receive_messages(
        messages_per_page=safe_max,
        visibility_timeout=safe_visibility,
    ):
        raw = getattr(msg, "content", None) or getattr(msg, "message_text", None) or ""
        payload: dict[str, Any]
        if isinstance(raw, str):
            try:
                payload = json.loads(raw)
            except Exception:
                payload = {"raw": raw}
        else:
            payload = {"raw": str(raw)}

        out.append(
            {
                "message_id": getattr(msg, "id", ""),
                "pop_receipt": getattr(msg, "pop_receipt", ""),
                "payload": payload,
            }
        )

    return out


def delete_wakeup_message(*, message_id: str, pop_receipt: str) -> None:
    """
    Borra un mensaje ya procesado de la cola.
    """
    queue_client = _build_queue_client()
    queue_client.delete_message(message=message_id, pop_receipt=pop_receipt)
