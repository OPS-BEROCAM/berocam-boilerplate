from __future__ import annotations

from typing import TYPE_CHECKING
import uuid
from uuid import UUID
import enum

from sqlalchemy import String, Enum, ForeignKey, UniqueConstraint, DateTime, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship
from datetime import datetime

from app.models import Base

# Solo para el analizador estático (no afecta a runtime)
if TYPE_CHECKING:
    from .user import User
    from .empresa import Empresa

class CanalAcceso(str, enum.Enum):
    whatsapp = "whatsapp"
    facebook = "facebook"
    instagram = "instagram"
    web = "web"


class UsuarioCanal(Base):
    __tablename__ = "usuarios_canal"

    id: Mapped[UUID] = mapped_column(primary_key=True, index=True, default=uuid.uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("user.id"), nullable=False)
    canal: Mapped[CanalAcceso] = mapped_column(Enum(CanalAcceso), nullable=False)
    canal_id: Mapped[str] = mapped_column(String(128), nullable=False)

    user: Mapped["User"] = relationship(back_populates="canales")

      # Nuevos campos de auditoría
    fecha_alta: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    fecha_baja: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


    __table_args__ = (
        UniqueConstraint("canal", "canal_id", "empresa_id", name="uq_user_canal_id"),
        Index("ix_usuario_canal_user_id", "user_id"),
    )
    empresa_id: Mapped[UUID] = mapped_column(ForeignKey("empresa.id"), nullable=False)
    empresa: Mapped["Empresa"] = relationship()

    
