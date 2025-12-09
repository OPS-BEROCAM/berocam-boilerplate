from __future__ import annotations
from typing import TYPE_CHECKING, Optional
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import String, Boolean, ForeignKey, Index
from uuid import UUID, uuid4

from app.models.base import Base

if TYPE_CHECKING:
    from .cuenta import Cuenta
    from .user import User

class Contacto(Base):
    __tablename__ = "contacto"
    __table_args__ = (Index("ix_contacto_user_id", "user_id"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)

    # 🔗 Relación con Cuenta
    cuenta_id: Mapped[UUID] = mapped_column("cuenta_id", ForeignKey("cuenta.id"), nullable=False)
    cuenta: Mapped["Cuenta"] = relationship(
        back_populates="contactos",
        foreign_keys="Contacto.cuenta_id",
    )

    # 👤 Relación con Usuario
    user_id: Mapped[UUID] = mapped_column(ForeignKey("user.id"), nullable=False)
    user: Mapped["User"] = relationship(back_populates="contactos")

    # 📌 Datos adicionales
    rol: Mapped[Optional[str]] = mapped_column(String(80))  # Ej: "administrador", "técnico"
    telefono: Mapped[Optional[str]] = mapped_column(String(20))
    email: Mapped[Optional[str]] = mapped_column(String(120))

    # ⭐ Marcador como contacto principal
    principal: Mapped[bool] = mapped_column(Boolean, default=False)
