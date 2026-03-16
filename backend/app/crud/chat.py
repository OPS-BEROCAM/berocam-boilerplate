from __future__ import annotations

from datetime import datetime, time, timedelta, timezone
from typing import Optional
from uuid import UUID, uuid4
import json

from sqlalchemy import select, and_, func, text
from sqlalchemy.orm import Session

from app.models import ChatSession, ChatMessage
# Nota: este CRUD asume que ChatMessage tiene los campos extra:
# role, turn_index, message_seq, channel (opcional), provider_msg_id,
# model_name, prompt_tokens, completion_tokens, total_tokens, latency_ms, meta_json.


# =============================================================================
# Sesiones
# =============================================================================

def get_or_create_session_for_today(
    db: Session,
    empresa_id: UUID,
    canal: str,
    canal_id: str,
    user_id: Optional[UUID] = None,
) -> ChatSession:
    """
    Devuelve la sesión activa del DÍA (UTC) para (empresa, canal, canal_id) o la crea.
    No cierra sesiones anteriores; cada día hay como máximo una por canal/empresa/canal_id.
    """
    utc_now = datetime.now(timezone.utc)
    today = utc_now.date()
    start_of_day = datetime.combine(today, time.min).replace(tzinfo=timezone.utc)
    end_of_day = start_of_day + timedelta(days=1)
     

    stmt = select(ChatSession).where(
        ChatSession.empresa_id == empresa_id,
        ChatSession.canal == canal,
        ChatSession.canal_id == canal_id,
        ChatSession.created_at >= start_of_day,
        ChatSession.created_at < end_of_day,
    )

    session_db = db.execute(stmt).scalars().first()

    if session_db is None:
        session_db = ChatSession(
            empresa_id=empresa_id,
            canal=canal,
            canal_id=canal_id,
            canal_confirmado=False,
            user_id=user_id,
            created_at=utc_now,
        )
       
        db.add(session_db)
        db.commit()
        db.refresh(session_db)

    stmt = select(func.count()).select_from(ChatMessage).where(
        and_(
        ChatMessage.session_id == session_db.id,
        ChatMessage.is_user == False))
    
    count = db.execute(stmt).scalar_one()
    
    new_session = count == 0
  
    return session_db,new_session 


# =============================================================================
# Helpers internos (turnos / secuencia / idempotencia)
# =============================================================================

def _get_last_turn_index(db: Session, session_id: UUID) -> Optional[int]:
    """
    Último turn_index usado en la sesión (o None si no hay mensajes).
    """
    return db.execute(
        select(func.max(ChatMessage.turn_index)).where(ChatMessage.session_id == session_id)
    ).scalar_one()

def _get_last_seq_in_turn(db: Session, session_id: UUID, turn_index: int) -> Optional[int]:
    """
    Último message_seq dentro de un turno concreto (o None si no hay).
    """
    return db.execute(
        select(func.max(ChatMessage.message_seq)).where(
            and_(ChatMessage.session_id == session_id, ChatMessage.turn_index == turn_index)
        )
    ).scalar_one()

def _dedupe_by_provider(db: Session, session_id: UUID, provider_msg_id: str) -> Optional[ChatMessage]:
    """
    Idempotencia para entradas de usuario desde webhooks (WhatsApp/Twilio).
    Si ya existe un mensaje de usuario con el mismo provider_msg_id en la sesión, lo devuelve.
    """
    return db.execute(
        select(ChatMessage).where(
            and_(
                ChatMessage.session_id == session_id,
                ChatMessage.provider_msg_id == provider_msg_id,
                ChatMessage.is_user.is_(True),
            )
        )
    ).scalar_one_or_none()

def get_or_create_batch_job_id(
    db: Session,
    session_id: UUID,
    *,
    now_utc: Optional[datetime] = None,
    gap_seconds: int = 15,
) -> tuple[UUID, bool, Optional[datetime]]:
    """
    Devuelve un job_id para batching por sesión.

    - Reutiliza el último job_id de mensaje de usuario si cayó dentro de `gap_seconds`.
    - Si no, genera uno nuevo.
    - En SQL Server, aplica lock de sesión con UPDLOCK/HOLDLOCK para serializar esta decisión
      y evitar doble creación concurrente.
    """
    now = now_utc or datetime.utcnow()
    safe_gap = max(int(gap_seconds), 0)
    cutoff = now - timedelta(seconds=safe_gap)
    dialect_name = (db.get_bind().dialect.name or "").lower()

    if dialect_name == "mssql":
        # Serializa por session_id para que dos hilos no creen job_id nuevo a la vez.
        db.execute(
            text(
                """
                SELECT id
                FROM chatsession WITH (UPDLOCK, HOLDLOCK)
                WHERE id = :session_id
                """
            ),
            {"session_id": str(session_id)},
        ).first()

        row = db.execute(
            text(
                """
                SELECT TOP (1) job_id, created_at
                FROM chatmessage WITH (UPDLOCK, HOLDLOCK)
                WHERE session_id = :session_id
                  AND is_user = 1
                  AND job_id IS NOT NULL
                ORDER BY created_at DESC, id DESC
                """
            ),
            {"session_id": str(session_id)},
        ).mappings().first()

        if row:
            last_job_id = row.get("job_id")
            last_created_at = row.get("created_at")
            if last_job_id and last_created_at and last_created_at >= cutoff:
                return UUID(str(last_job_id)), False, last_created_at
            return uuid4(), True, last_created_at

        return uuid4(), True, None

    stmt = (
        select(ChatMessage.job_id, ChatMessage.created_at)
        .where(
            ChatMessage.session_id == session_id,
            ChatMessage.is_user.is_(True),
            ChatMessage.job_id.is_not(None),
        )
        .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc())
        .limit(1)
    )
    row = db.execute(stmt).first()
    if row:
        last_job_id, last_created_at = row
        if last_job_id and last_created_at and last_created_at >= cutoff:
            return last_job_id, False, last_created_at
        return uuid4(), True, last_created_at

    return uuid4(), True, None


# =============================================================================
# Mensajes (función ÚNICA: compat + extendida)
# =============================================================================

def create_message(
    db: Session,
    session_id: UUID,
    content: str,
    is_user: bool = True,
    *,
    # ---- extendidos (opcionales) ----
    channel: Optional[str] = None,
    provider_msg_id: Optional[str] = None,
    role: Optional[str] = None,
    turn_index: Optional[int] = None,
    message_seq: Optional[int] = None,
    model_name: Optional[str] = None,
    prompt_tokens: Optional[int] = None,
    completion_tokens: Optional[int] = None,
    total_tokens: Optional[int] = None,
    latency_ms: Optional[int] = None,
    meta_json: Optional[dict] = None,
    job_id: Optional[UUID] = None,
) -> ChatMessage:
    """
    Crea un mensaje calculando turnos/orden y soportando idempotencia y métricas.
    COMPATIBILIDAD: los cuatro primeros parámetros son exactamente los de tu función original.

    Reglas:
    - Mensaje de usuario (is_user=True):
        * Idempotencia por provider_msg_id: si llega repetido, devuelve el existente.
        * Abre un NUEVO turno => turn_index = (max_turn or -1) + 1, message_seq = 0.
        * role por defecto = "user" (si no se pasa).
    - Mensaje del assistant/system (is_user=False):
        * Se añade al ÚLTIMO turno de la sesión (o 0 si no hay).
        * message_seq = (max_seq en el turno) + 1 (o 1 si no hay).
        * role por defecto = "assistant" (o usa el que pases, ej. "system").

    Tokens:
    - Si no pasas total_tokens pero sí prompt/completion, se suman automáticamente.
    """
    # Idempotencia de entradas del usuario (webhook reintentado)
    if is_user and provider_msg_id:
        existing = _dedupe_by_provider(db, session_id, provider_msg_id)
        if existing:
            return existing

    # Rol efectivo
    eff_role = role or ("user" if is_user else "assistant")

    # Determinar turno y secuencia
    eff_turn = turn_index
    eff_seq = message_seq

    if eff_turn is None:
        if is_user:
            last_turn = _get_last_turn_index(db, session_id)
            eff_turn = (last_turn if last_turn is not None else -1) + 1
            eff_seq = 0
        else:
            last_turn = _get_last_turn_index(db, session_id)
            eff_turn = last_turn if last_turn is not None else 0
            if eff_seq is None:
                last_seq = _get_last_seq_in_turn(db, session_id, eff_turn)
                eff_seq = (last_seq if last_seq is not None else 0) + 1

    if eff_seq is None:
        last_seq = _get_last_seq_in_turn(db, session_id, eff_turn)
        eff_seq = (last_seq if last_seq is not None else -1) + 1

    # Tokens efectivos
    eff_total_tokens = total_tokens
    if eff_total_tokens is None and (prompt_tokens is not None or completion_tokens is not None):
        eff_total_tokens = (prompt_tokens or 0) + (completion_tokens or 0)

    # Insert
    msg = ChatMessage(
        session_id=session_id,
        content=content,
        is_user=is_user,
        role=eff_role,
        turn_index=eff_turn,
        message_seq=eff_seq,
        channel=channel,
        provider_msg_id=provider_msg_id,
        model_name=model_name,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=eff_total_tokens,
        latency_ms=latency_ms,
        meta_json=None if meta_json is None else json.dumps(meta_json, ensure_ascii=False),
        job_id=job_id,
        created_at=datetime.utcnow(),
    )
    db.add(msg)
    db.commit()
    db.refresh(msg)
    return msg


# =============================================================================
# Lecturas / Historial
# =============================================================================

def get_user_history(db: Session, user_id: UUID) -> list[ChatSession]:
    """
    Devuelve todas las sesiones del usuario (más recientes primero) y
    ordena los mensajes de cada sesión por (turn_index, message_seq, created_at, id).
    """
    stmt = (
        select(ChatSession)
        .where(ChatSession.user_id == user_id)
        .order_by(ChatSession.created_at.desc())
    )
    sessions = db.execute(stmt).scalars().all()

    for session in sessions:
        # Si la relación ya trae los mensajes, los ordenamos de forma determinista
        session.messages.sort(
            key=lambda m: (
                getattr(m, "turn_index", 0),
                getattr(m, "message_seq", 0),
                m.created_at,
                m.id,
            )
        )
    return sessions


def get_current_session_messages(
    db: Session,
    empresa_id: UUID,
    canal: str,
    canal_id: str,
) -> list[ChatMessage]:
    """
    Devuelve los mensajes de la sesión ACTUAL (del día en curso), ordenados por turno/seq.
    """
      
    session,new_session = get_or_create_session_for_today(
        db,
        empresa_id=empresa_id,
        canal=canal,
        canal_id=canal_id,
    )
    stmt = (
        select(ChatMessage)
        .where(ChatMessage.session_id == session.id)
        .order_by(
            ChatMessage.turn_index.asc(),
            ChatMessage.message_seq.asc(),
            ChatMessage.created_at.asc(),
            ChatMessage.id.asc(),
        )
    )
    return db.execute(stmt).scalars().all()


def get_session_messages(db: Session, session_id: UUID) -> list[ChatMessage]:
    """
    Devuelve los mensajes de una sesión específica, ordenados por turno/seq.
    """
    stmt = (
        select(ChatMessage)
        .where(ChatMessage.session_id == session_id)
        .order_by(
            ChatMessage.turn_index.asc(),
            ChatMessage.message_seq.asc(),
            ChatMessage.created_at.asc(),
                
        )
    )
    return db.execute(stmt).scalars().all()
