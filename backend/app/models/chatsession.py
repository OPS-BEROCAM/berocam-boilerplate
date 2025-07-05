from __future__ import annotations

from datetime import datetime 
from typing import List
from uuid import UUID, uuid4
from app.models.base import Base

from sqlalchemy import DateTime, ForeignKey, String
from typing import Optional
from sqlalchemy.orm import Mapped, mapped_column, relationship



class ChatSession(Base):
    __tablename__ = "chatsession"

    # Identificador único
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)

    # Marca de tiempo de creación
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    # Empresa a la que pertenece la sesión (siempre presente)
    empresa_id: Mapped[UUID] = mapped_column(ForeignKey("empresa.id"), nullable=False)
    empresa: Mapped["Empresa"] = relationship()

    # Usuario identificado (opcional)
    user_id: Mapped[Optional[UUID]] = mapped_column(ForeignKey("user.id"), nullable=True)
    user: Mapped[Optional["User"]] = relationship(back_populates="chat_sessions")

    # Datos del canal si es un visitante no autenticado
    canal: Mapped[Optional[str]] = mapped_column(String(50))         # Ej: "whatsapp"
    canal_id: Mapped[Optional[str]] = mapped_column(String(100))     # Ej: número +34...
    canal_confirmado: Mapped[bool] = mapped_column(default=False)    # Vinculado a UsuarioCanal o no

    # Relación con los mensajes de la sesión
    messages: Mapped[List["ChatMessage"]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan"
    )

class ChatMessage(Base):
    __tablename__ = "chatmessage"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    content: Mapped[str]
    is_user: Mapped[bool]

    session_id: Mapped[UUID] = mapped_column(ForeignKey("chatsession.id"))
    session: Mapped["ChatSession"] = relationship(back_populates="messages")