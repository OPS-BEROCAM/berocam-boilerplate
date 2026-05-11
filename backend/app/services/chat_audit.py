# app/services/chat_audit.py
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Dict, List
from uuid import UUID
import json
import logging
import re

from sqlalchemy import select, func, and_
from sqlalchemy.orm import Session

from app.models.chatsession import ChatSession, ChatMessage
from app.models.help_request import HelpRequest
from app.models.orden_servicio import OrdenServicio
from app.models.cache_store import CacheStore

# Reutilizamos el mismo LLM que usa LangGraph
from app.services.llm import llm
from app.services.langfuse import build_langchain_config, build_langfuse_metadata

logger = logging.getLogger(__name__)

AUDIT_CACHE_PREFIX = "chat_audit:last_run:"


def _cache_key(empresa_id: UUID) -> str:
    return f"{AUDIT_CACHE_PREFIX}{empresa_id}"


def _get_last_run(db: Session, empresa_id: UUID) -> datetime:
    """
    Última vez que se ejecutó la auditoría para esta empresa.
    Si no hay registro, usamos "hace 1 hora" como arranque.
    """
    key = _cache_key(empresa_id)
    row = db.get(CacheStore, key)
    if row:
        try:
            return datetime.fromisoformat(row.value)
        except Exception:
            logger.warning(
                "[CHAT-AUDIT] Valor inválido en CacheStore %s=%r, usando fallback.",
                key,
                row.value,
            )
    return datetime.utcnow() - timedelta(hours=1)


def _set_last_run(db: Session, empresa_id: UUID, when: datetime) -> None:
    key = _cache_key(empresa_id)
    val = when.isoformat()
    row = db.get(CacheStore, key)
    if row:
        row.value = val
        row.expires_at = when + timedelta(days=30)
    else:
        row = CacheStore(
            key=key,
            value=val,
            created_at=when,
            expires_at=when + timedelta(days=30),
        )
    db.add(row)
    db.commit()


def _get_active_sessions(
    db: Session,
    empresa_id: UUID,
    since_ts: datetime,
    until_ts: datetime,
) -> List[ChatSession]:
    """
    Sesiones que han tenido mensajes nuevos en el intervalo [since_ts, until_ts].
    """
    stmt = (
        select(ChatSession)
        .join(ChatMessage, ChatMessage.session_id == ChatSession.id)
        .where(
            ChatSession.empresa_id == empresa_id,
            ChatMessage.created_at >= since_ts,
            ChatMessage.created_at <= until_ts,
        )
        .distinct()
    )
    return list(db.execute(stmt).scalars().all())


def _compute_session_flags(
    db: Session,
    empresa_id: UUID,
    session: ChatSession,
) -> dict[str, Any]:
    """
    Calcula flags auxiliares para pasar al LLM:
    - has_help_request: ya hay help_request para esta sesión.
    - has_order: hay alguna orden cercana en el tiempo para el usuario.
    """
    # ¿Ya hay help_request para esta sesión?
    has_help = (
        db.query(HelpRequest.id)
        .filter(
            HelpRequest.empresa_id == empresa_id,
            HelpRequest.session_id == session.id,
        )
        .first()
        is not None
    )

    has_order = False

    # Si hay user_id, miramos órdenes de ese usuario en ventana temporal
    if session.user_id:
        ts_min, ts_max = (
            db.execute(
                select(
                    func.min(ChatMessage.created_at),
                    func.max(ChatMessage.created_at),
                ).where(ChatMessage.session_id == session.id)
            )
            .first()
            or (None, None)
        )

        if ts_min and ts_max:
            window_start = ts_min - timedelta(minutes=5)
            window_end = ts_max + timedelta(minutes=5)
            has_order = (
                db.query(OrdenServicio.id)
                .filter(
                    OrdenServicio.empresa_id == empresa_id,
                    OrdenServicio.user_id == session.user_id,
                    OrdenServicio.fecha_creacion >= window_start,
                    OrdenServicio.fecha_creacion <= window_end,
                )
                .first()
                is not None
            )

    return {
        "has_help_request": has_help,
        "has_order": has_order,
    }


def _get_last_messages(db: Session, session_id: UUID, max_msgs: int = 50) -> List[ChatMessage]:
    """
    Últimos N mensajes de la sesión, ordenados cronológicamente.
    """
    msgs = (
        db.query(ChatMessage)
        .filter(ChatMessage.session_id == session_id)
        .order_by(ChatMessage.created_at.desc())
        .limit(max_msgs)
        .all()
    )
    # los hemos sacado en DESC; los invertimos para que queden ASC
    msgs.reverse()
    return msgs


def _build_history_text(messages: List[ChatMessage]) -> str:
    lines: List[str] = []
    for m in messages:
        role = (m.role or "").lower()
        if m.is_user or role == "user":
            speaker = "USUARIO"
        elif role == "assistant":
            speaker = "BOT"
        elif role == "system":
            speaker = "SISTEMA"
        else:
            speaker = "DESCONOCIDO"

        ts = m.created_at.isoformat(timespec="seconds") if m.created_at else ""
        lines.append(f"[{ts}] {speaker}: {m.content}")
    return "\n".join(lines)


AUDIT_SYSTEM_PROMPT = """
Eres un auditor automático de calidad de conversaciones del asistente Néstor y usuarios finales.

Dispones de:
- El historial de mensajes de una única sesión.
- Dos banderas calculadas desde la base de datos:
  * has_help_request: indica si ya existe un help_request asociado a esta sesión.
  * has_order: indica si existe una orden de servicio creada cerca en el tiempo
    para el mismo usuario/empresa.

Tu objetivo es detectar anomalías en el comportamiento del bot que puedan dejar al usuario desatendido o causar problemas de servicio.

En particular, debes prestar atención a:

1) El bot dice o da a entender que:
    - va a avisar a un supervisor humano
    - una persona del equipo se pondrá en contacto,
    - va a escalar el caso a un humano,
    - “alguien te llamará”, “un agente se comunicará contigo”, etc.
Y AL MISMO TIEMPO has_help_request = false.
→ marca kind = "missing_help_request".

2) El bot comunica claramente un éxito en la contratación / alta / reserva /
   creación de reserva u orden (ej. "he creado tu orden", "contratación completada", "Se ha completado tu reserva", etc.),
   pero has_order = false.
   → marca kind = "missing_order".

También puedes detectar otras anomalías relevantes si de verdad requieren revisión
humana (ej. contradicciones fuertes, cortocircuitos en el flujo, etc.) usando
kind = "other".

SEVERIDAD:
- "low": detalle menor o duda leve.
- "medium": posible error pero con impacto moderado.
- "high": posible error serio en reglas de negocio (ej. se prometen cosas que
  no se han ejecutado, o la conversación puede dejar al usuario desatendido).

SALIDA:
Devuelve EXCLUSIVAMENTE un JSON válido con el formato:

{
  "anomalies": [
    {
      "kind": "missing_help_request" | "missing_order" | "other",
      "severity": "low" | "medium" | "high",
      "summary": "Resumen corto en el idioma predominante del usuario (1-2 frases).",
      "details": "Explicación algo más larga de la anomalía.",
      "needs_human": true | false
    }
  ]
}

Si no hay anomalías relevantes, devuelve:

{ "anomalies": [] }
""".strip()


def _safe_json_from_llm(text: str) -> Dict[str, Any]:
    """
    Intenta parsear el JSON devuelto por el LLM, tolerando que venga
    envuelto en texto o ```json ...```.
    """
    text = text.strip()
    # quitar fences tipo ```json ... ```
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*", "", text)
        text = re.sub(r"```$", "", text).strip()

    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return data
    except Exception:
        pass

    m = re.search(r"\{.*\}", text, re.DOTALL)
    if m:
        try:
            data = json.loads(m.group(0))
            if isinstance(data, dict):
                return data
        except Exception:
            pass

    return {"anomalies": []}


def _analyze_session_with_llm(
    *,
    history_text: str,
    empresa_id: UUID,
    dominio: str,
    session: ChatSession,
    flags: dict[str, Any],
) -> Dict[str, Any]:
    """
    Llama al LLM con el prompt de auditoría y devuelve el dict con "anomalies".
    """
    if not history_text.strip():
        return {"anomalies": []}

    meta = f"""
METADATOS SESIÓN:
- empresa_id: {empresa_id}
- dominio: {dominio}
- session_id: {session.id}
- user_id: {session.user_id}
- canal: {session.canal} / canal_id: {session.canal_id}
- has_help_request: {flags.get("has_help_request")}
- has_order: {flags.get("has_order")}
""".strip()

    prompt = f"{AUDIT_SYSTEM_PROMPT}\n\n{meta}\n\nHISTORIAL COMPLETO:\n{history_text}\n"
    try:
        invoke_config = build_langchain_config(
            metadata=build_langfuse_metadata(
                session_id=str(session.id),
                user_id=str(session.user_id) if session.user_id else None,
                tags=["chat_audit"],
                metadata={
                    "empresa_id": str(empresa_id),
                    "dominio": dominio,
                    "node": "chat_audit",
                },
            ),
            auto_langfuse=True,
        )
        res = llm.invoke(prompt, config=invoke_config)
        content = getattr(res, "content", res)
        return _safe_json_from_llm(str(content))
    except Exception as e:
        logger.exception("[CHAT-AUDIT] Error al invocar el LLM para session_id=%s: %s", session.id, e)
        return {"anomalies": []}


def run_chat_audit(
    db: Session,
    empresa_id: UUID,
    dominio: str,
    *,
    debug: bool = False,
    dry_run: bool = False,
) -> Dict[str, Any]:
    """
    Revisa las sesiones que han tenido actividad desde el último lanzamiento
    y genera HelpRequest de tipo 'bot_issue' cuando encuentra anomalías que
    requieren intervención humana.

    - debug=True   → devuelve detalles por sesión/anomalía.
    - dry_run=True → no crea ni modifica nada en BD (implica debug).
    """
    now = datetime.utcnow()
    since_ts = _get_last_run(db, empresa_id)
    until_ts = now

    sessions = _get_active_sessions(db, empresa_id, since_ts, until_ts)

    metrics: Dict[str, Any] = {
        "since": since_ts.isoformat(),
        "until": until_ts.isoformat(),
        "sessions_found": len(sessions),
        "sessions_audited": 0,
        "total_anomalies": 0,
        "help_requests_created": 0,
        "help_requests_would_create": 0,
        "skipped_existing_help_request": 0,
        "errors": 0,
    }
    if debug or dry_run:
        metrics["details"] = []

    for session in sessions:
        try:
            flags = _compute_session_flags(db, empresa_id, session)
            messages = _get_last_messages(db, session.id, max_msgs=50)
            history_text = _build_history_text(messages)
            analysis = _analyze_session_with_llm(
                history_text=history_text,
                empresa_id=empresa_id,
                dominio=dominio,
                session=session,
                flags=flags,
            )

            anomalies = analysis.get("anomalies") or []
            if not isinstance(anomalies, list):
                anomalies = []

            metrics["sessions_audited"] += 1
            metrics["total_anomalies"] += len(anomalies)

            # Nos quedamos con las que realmente requieren humano
            actionable = [
                a for a in anomalies
                if isinstance(a, dict) and a.get("needs_human") is True
            ]
            if not actionable:
                if debug or dry_run:
                    metrics["details"].append(
                        {
                            "session_id": str(session.id),
                            "user_id": str(session.user_id) if session.user_id else None,
                            "anomalies": anomalies,
                            "actionable": [],
                        }
                    )
                continue

            # ¿Ya hay una help_request "viva" para esta sesión?
            existing = (
                db.query(HelpRequest)
                .filter(
                    HelpRequest.empresa_id == empresa_id,
                    HelpRequest.session_id == session.id,
                    HelpRequest.kind == "bot_issue",
                    HelpRequest.status.in_(["pending", "in_progress"]),
                )
                .first()
            )
            if existing:
                metrics["skipped_existing_help_request"] += 1
                if debug or dry_run:
                    metrics["details"].append(
                        {
                            "session_id": str(session.id),
                            "user_id": str(session.user_id) if session.user_id else None,
                            "anomalies": actionable,
                            "existing_help_request_id": str(existing.id),
                        }
                    )
                continue

            # Construimos el resumen a partir de la primera anomalía accionable
            first = actionable[0]
            summary = first.get("summary") or "Anomalía detectada en la conversación del bot"
            # Guardamos el detalle completo de anomalías en comments como JSON
            comments = json.dumps(
                {
                    "dominio": dominio,
                    "session_id": str(session.id),
                    "flags": flags,
                    "anomalies": actionable,
                },
                ensure_ascii=False,
            )

            if dry_run:
                metrics["help_requests_would_create"] += 1
            else:
                hr = HelpRequest(
                    session_id=session.id,
                    empresa_id=empresa_id,
                    user_id=session.user_id,
                    summary=summary[:500],
                    comments=comments,
                    kind="bot_issue",
                    status="pending",
                )
                db.add(hr)
                db.commit()
                metrics["help_requests_created"] += 1

            if debug or dry_run:
                metrics["details"].append(
                    {
                        "session_id": str(session.id),
                        "user_id": str(session.user_id) if session.user_id else None,
                        "flags": flags,
                        "actionable_anomalies": actionable,
                        "created": not dry_run,
                    }
                )

        except Exception as e:
            db.rollback()
            metrics["errors"] += 1
            logger.exception("[CHAT-AUDIT] Error auditando session_id=%s: %s", getattr(session, "id", None), e)
            if debug or dry_run:
                metrics["details"].append(
                    {
                        "session_id": str(getattr(session, "id", None)),
                        "error": str(e),
                    }
                )
            continue

    # Sólo si no es dry_run avanzamos el puntero de última ejecución
    if not dry_run:
        _set_last_run(db, empresa_id, now)

    return metrics
