from __future__ import annotations
from typing import TYPE_CHECKING, Optional
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import String, Boolean, ForeignKey
from uuid import UUID, uuid4

from app.models.base import Base

if TYPE_CHECKING:
    from .cliente import Cliente
    from .user import User

class Contacto(Base):
    __tablename__ = "contacto"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)

    # 🔗 Relación con Cliente
    cliente_id: Mapped[UUID] = mapped_column(ForeignKey("cliente.id"), nullable=False)
    cliente: Mapped["Cliente"] = relationship(back_populates="contactos")
    cuenta_id: Mapped[Optional[UUID]] = mapped_column(ForeignKey("cuenta.id"), nullable=True)
    cuenta = relationship("Cuenta")

    # 👤 Relación con Usuario
    user_id: Mapped[UUID] = mapped_column(ForeignKey("user.id"), nullable=False)
    user: Mapped["User"] = relationship(back_populates="contactos")

    # 📌 Datos adicionales
    rol: Mapped[Optional[str]] = mapped_column(String(80))  # Ej: "administrador", "técnico"
    telefono: Mapped[Optional[str]] = mapped_column(String(20))
    email: Mapped[Optional[str]] = mapped_column(String(120))

    # ⭐ Marcador como contacto principal
    principal: Mapped[bool] = mapped_column(Boolean, default=False)
