from __future__ import annotations
from typing import Optional, TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import String, Text, DateTime, ForeignKey, CheckConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models import Base
 

if TYPE_CHECKING:
    from .user import User
    from .empresa import Empresa


class HelpRequest(Base):
    __tablename__ = "help_request"
    __table_args__ = (
        CheckConstraint("status IN ('pending','in_progress','closed')", name="ck_help_request_status"),
    )
    

    # 🔑 Identificador
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)

    # 🔁 Contexto
    session_id: Mapped[UUID] = mapped_column(nullable=False, index=True)

    empresa_id: Mapped[UUID] = mapped_column(ForeignKey("empresa.id"), nullable=False, index=True)
    empresa: Mapped["Empresa"] = relationship(back_populates="help_requests")

    # 👤 Usuario que inicia (opcional)
    user_id: Mapped[Optional[UUID]] = mapped_column(ForeignKey("user.id"), nullable=True, index=True)
    user: Mapped[Optional["User"]] = relationship(
        "User",
        foreign_keys=[user_id],
        back_populates="help_requests_created",
    )

    # 👤 Usuario que cierra (opcional)
    updated_by_id: Mapped[Optional[UUID]] = mapped_column(ForeignKey("user.id"), nullable=True, index=True)
    updated_by: Mapped[Optional["User"]] = relationship(
        "User",
        foreign_keys=[updated_by_id],
        back_populates="help_requests_updated",
    )

    # 📄 Datos
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    comments: Mapped[str] = mapped_column(Text, nullable=True, default=None)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)   # 'user_request' | 'bot_issue'| 'notification' | ...
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending", index=True)

    # ⏱️ Trazas
    created_at: Mapped[str] = mapped_column(DateTime, nullable=False, server_default=text("SYSUTCDATETIME()"))
    last_updated_at: Mapped[Optional[str]] = mapped_column(DateTime, nullable=True)



