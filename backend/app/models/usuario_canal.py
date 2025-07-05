from __future__ import annotations

import uuid
from uuid import UUID
import enum

from sqlalchemy import String, Enum, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models import Base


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

    __table_args__ = (
        UniqueConstraint("canal", "canal_id", name="uq_user_canal_id"),
    )
    empresa_id: Mapped[UUID] = mapped_column(ForeignKey("empresa.id"), nullable=False)
    empresa: Mapped["Empresa"] = relationship()

