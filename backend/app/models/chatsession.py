from __future__ import annotations

from datetime import datetime 
from typing import List
from uuid import UUID, uuid4
from app.models.base import Base

from sqlalchemy import DateTime, ForeignKey, String, Integer, Index
from sqlalchemy import UnicodeText
from typing import Optional,TYPE_CHECKING
from sqlalchemy.orm import Mapped, mapped_column, relationship

if TYPE_CHECKING:
    from app.models.empresa import Empresa
    from app.models.user import User
     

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
        cascade="all, delete-orphan",
        order_by="(ChatMessage.turn_index, ChatMessage.message_seq, ChatMessage.created_at)"
    )

    __table_args__ = (
           
            # Filtro base por empresa.
            Index("ix_chat_session_empresa", "empresa_id"),
            # Filtro compuesto por empresa+canal, incluyendo columnas de lectura frecuente en SQL Server.
            Index(
                "ix_chat_session_empresa_canal",
                "empresa_id",
                "canal",
                mssql_include=["created_at", "user_id", "canal_id"],
            ),
            # Búsquedas y joins frecuentes.
            Index("ix_chat_session_user", "user_id"),
            Index("ix_chat_session_canal_id", "canal_id"),
            Index("IX_chatsession_empresa_createdat", "empresa_id", "created_at") ,
            # el índice único filtrado para idempotencia lo creamos en la migración (ver abajo) 
    )

class ChatMessage(Base):
    __tablename__ = "chatmessage"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    content: Mapped[str] = mapped_column(UnicodeText, nullable=False)
    is_user: Mapped[bool]
    role: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)  # "user"|"assistant"|"system"

    # Relación con la sesión de chat
    session_id: Mapped[UUID] = mapped_column(ForeignKey("chatsession.id"))
    session: Mapped["ChatSession"] = relationship(back_populates="messages")

    # Índice de turno y secuencia del mensaje
    turn_index: Mapped[int] = mapped_column(Integer, default=0)   # 0..n
    message_seq: Mapped[int] = mapped_column(Integer, default=0)  # 0 para user; 1..n para assistant/system

    # Datos del canal si es un visitante no autenticado
    channel: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)

    # ID del mensaje en el canal externo (para whatsapp, etc.)
    provider_msg_id: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    job_id: Mapped[Optional[UUID]] = mapped_column(nullable=True)

    # Métricas del LLM
    model_name:        Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    prompt_tokens:     Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    completion_tokens: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    total_tokens:      Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    latency_ms:        Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

     # Libre para adjuntar info (json serializado), como por ejemplo URL de un archivo adjunto 
    meta_json: Mapped[Optional[str]] = mapped_column(UnicodeText, nullable=True)

    __table_args__ = (
        Index(
            "ix_chat_message_session_created_desc",
            "id",
            # SQLAlchemy permite dirección de ordenación en índices
            # para SQL Server: se utiliza la expresión .desc()
            # y el dialecto genera el índice correspondiente.
            # En algunas versiones, puede ser necesario un índice ASC y usar TOP(1) DESC con seek.
            # Si el motor/versión no soporta DESC en índice, mantener igualmente el compuesto.
            created_at.desc(),
        ),
        Index("ix_chatmessage_session_turn_seq", "session_id", "turn_index", "message_seq"),
            # el índice único filtrado para idempotencia lo creamos en la migración (ver abajo),
        Index("IX_chatmessage_session_createdat", "session_id", "created_at" ),
        Index("ix_chatmessage_session_job_created", "session_id", "job_id", "created_at"),
            # el índice único filtrado para idempotencia lo creamos en la migración (ver abajo)            
     
    )
        
