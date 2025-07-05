from datetime import datetime, date, time, timedelta
from uuid import UUID
from sqlalchemy.orm import Session
from sqlalchemy import select
from datetime import datetime, time, timedelta, timezone

from app.models import ChatSession, ChatMessage

from datetime import datetime, date, time, timedelta, timezone
from uuid import UUID
from sqlalchemy.orm import Session
from sqlalchemy import select, and_

from app.models import ChatSession, ChatMessage


# 🔁 Obtener o crear una sesión activa para el canal + empresa del día
def get_or_create_session_for_today(
    db: Session,
    empresa_id: UUID,
    canal: str,
    canal_id: str,
    user_id: UUID | None = None
) -> ChatSession:
    utc_now = datetime.now(timezone.utc)
    today = utc_now.date()
    start_of_day = datetime.combine(today, time.min).replace(tzinfo=timezone.utc)
    end_of_day = datetime.combine(today + timedelta(days=1), time.min).replace(tzinfo=timezone.utc)

    # Buscar sesión para ese canal/empresa en el día
    stmt = select(ChatSession).where(
        ChatSession.empresa_id == empresa_id,
        ChatSession.canal == canal,
        ChatSession.canal_id == canal_id,
        ChatSession.created_at >= start_of_day,
        ChatSession.created_at < end_of_day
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

    return session_db


# ✉️ Crear mensaje dentro de una sesión
def create_message(db: Session, session_id: UUID, content: str, is_user: bool = True) -> ChatMessage:
    new_message = ChatMessage(
        session_id=session_id,
        content=content,
        is_user=is_user,
        created_at=datetime.utcnow()
    )
    db.add(new_message)
    db.commit()
    db.refresh(new_message)
    return new_message


# 🧾 Historial completo de un usuario (cuando hay user_id)
def get_user_history(db: Session, user_id: UUID) -> list[ChatSession]:
    stmt = (
        select(ChatSession)
        .where(ChatSession.user_id == user_id)
        .order_by(ChatSession.created_at.desc())
    )
    sessions = db.execute(stmt).scalars().all()
    for session in sessions:
        session.messages.sort(key=lambda m: m.created_at)
    return sessions


# 📜 Mensajes de la sesión activa del canal actual
def get_current_session_messages(
    db: Session,
    empresa_id: UUID,
    canal: str,
    canal_id: str
) -> list[ChatMessage]:
    session = get_or_create_session_for_today(
        db,
        empresa_id=empresa_id,
        canal=canal,
        canal_id=canal_id
    )

    stmt = (
        select(ChatMessage)
        .where(ChatMessage.session_id == session.id)
        .order_by(ChatMessage.created_at.asc())
    )
    return db.execute(stmt).scalars().all()


# 📜 Mensajes de una sesión específica
def get_session_messages(db: Session, session_id: UUID) -> list[ChatMessage]:
    stmt = (
        select(ChatMessage)
        .where(ChatMessage.session_id == session_id)
        .order_by(ChatMessage.created_at.asc())
    )
    return db.execute(stmt).scalars().all()
