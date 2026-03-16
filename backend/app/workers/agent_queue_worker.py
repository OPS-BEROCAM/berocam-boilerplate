from __future__ import annotations

import argparse
import time

from app.core.db import SessionLocal
from app.infra.queue_client import delete_wakeup_message, dequeue_wakeup_messages
from app.services.agent_worker_service import process_wakeup_payload
from app.utils.logger import logger


ACK_STATUSES = {
    "done",
    "done_no_output",
    "already_done",
    "already_terminal",
    "not_claimed",
    "invalid_payload",
    "invalid_session_id",
}


def run_once(
    *,
    max_messages: int = 5,
    visibility_timeout: int = 30,
    lock_ttl_seconds: int = 60,
) -> int:
    """
    Consume un lote de mensajes y procesa cada uno.
    Devuelve cantidad de mensajes recibidos.
    """
    envelopes = dequeue_wakeup_messages(
        max_messages=max_messages,
        visibility_timeout=visibility_timeout,
    )
    if not envelopes:
        return 0

    for env in envelopes:
        payload = env.get("payload") or {}
        message_id = str(env.get("message_id") or "")
        pop_receipt = str(env.get("pop_receipt") or "")

        with SessionLocal() as db:
            result = process_wakeup_payload(
                db,
                payload,
                lock_ttl_seconds=lock_ttl_seconds,
            )
        status = result.get("status")
        logger.info(
            "[AGENT_WORKER] wakeup status=%s session_id=%s job_id=%s",
            status,
            payload.get("session_id"),
            payload.get("job_id"),
        )

        if status in ACK_STATUSES and message_id and pop_receipt:
            try:
                delete_wakeup_message(message_id=message_id, pop_receipt=pop_receipt)
            except Exception:
                logger.exception("[AGENT_WORKER] no se pudo borrar mensaje de cola")

    return len(envelopes)


def run_forever(
    *,
    poll_seconds: float = 1.5,
    max_messages: int = 5,
    visibility_timeout: int = 30,
    lock_ttl_seconds: int = 60,
    idle_log_every: int = 10,
) -> None:
    """
    Bucle continuo de consumo.
    """
    safe_sleep = max(float(poll_seconds), 0.1)
    safe_idle_log_every = max(int(idle_log_every), 0)
    empty_polls = 0
    while True:
        try:
            n = run_once(
                max_messages=max_messages,
                visibility_timeout=visibility_timeout,
                lock_ttl_seconds=lock_ttl_seconds,
            )
            if n == 0:
                empty_polls += 1
                if safe_idle_log_every > 0 and (empty_polls % safe_idle_log_every) == 0:
                    logger.info(
                        "[AGENT_WORKER] cola vacia: %s polls consecutivos sin mensajes (sleep=%.1fs)",
                        empty_polls,
                        safe_sleep,
                    )
                time.sleep(safe_sleep)
            else:
                empty_polls = 0
        except KeyboardInterrupt:
            logger.info("[AGENT_WORKER] detenido por KeyboardInterrupt")
            return
        except Exception:
            logger.exception("[AGENT_WORKER] error en loop principal")
            time.sleep(safe_sleep)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Worker de cola para señales de agent-inbox")
    parser.add_argument("--once", action="store_true", help="Procesa un único lote y sale")
    parser.add_argument("--poll-seconds", type=float, default=1.5)
    parser.add_argument("--max-messages", type=int, default=5)
    parser.add_argument("--visibility-timeout", type=int, default=30)
    parser.add_argument("--lock-ttl-seconds", type=int, default=60)
    parser.add_argument("--idle-log-every", type=int, default=10, help="Log de inactividad cada N polls vacios; 0 desactiva")
    return parser


def main() -> None:
    args = _build_parser().parse_args()
    if args.once:
        run_once(
            max_messages=args.max_messages,
            visibility_timeout=args.visibility_timeout,
            lock_ttl_seconds=args.lock_ttl_seconds,
        )
        return
    run_forever(
        poll_seconds=args.poll_seconds,
        max_messages=args.max_messages,
        visibility_timeout=args.visibility_timeout,
        lock_ttl_seconds=args.lock_ttl_seconds,
        idle_log_every=args.idle_log_every,
    )


if __name__ == "__main__":
    main()
