from __future__ import annotations
from typing import TYPE_CHECKING, Optional, List
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import String, Boolean, ForeignKey, UniqueConstraint
from uuid import UUID, uuid4
from pydantic import EmailStr
from app.models.base import Base

if TYPE_CHECKING:
    from .role import Role
    from .empresa import Empresa
    from .usuario_canal import UsuarioCanal
    from .item import Item
    from .chat_session import ChatSession
    from .orden_servicio import OrdenServicio
    from .help_request import HelpRequest
    from .contacto import Contacto

class User(Base):
    __tablename__ = "user"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    email: Mapped[EmailStr] = mapped_column(String(255), nullable=True)
  
    nombre: Mapped[Optional[str]] = mapped_column(String, default=None)
    apellido_1: Mapped[Optional[str]] = mapped_column(String, default=None)
    apellido_2: Mapped[Optional[str]] = mapped_column(String, default=None)
  
    hashed_password: Mapped[str] = mapped_column(String)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    # 🔐 Rol del usuario
    role_id: Mapped[Optional[UUID]] = mapped_column(ForeignKey("role.id"), default=None)
    role: Mapped[Optional["Role"]] = relationship(back_populates="users")

    # 🏢 Empresa a la que pertenece este usuario
    empresa_id: Mapped[UUID | None] = mapped_column(ForeignKey("empresa.id"), nullable=True)
    empresa: Mapped["Empresa"] = relationship(back_populates="usuarios")

    # 🌐 Canales de contacto (WhatsApp, Web, etc.)
    canales: Mapped[List["UsuarioCanal"]] = relationship(back_populates="user", cascade="all, delete-orphan")

    # 🧾 Órdenes realizadas por este usuario
    ordenes: Mapped[List["OrdenServicio"]] = relationship(back_populates="user", cascade="all, delete-orphan")

    # 🛍️ Ítems, si los mantienes
    items: Mapped[List["Item"]] = relationship(back_populates="owner", cascade="all, delete-orphan")

    # 💬 Sesiones de chat
    chat_sessions: Mapped[List["ChatSession"]] = relationship(back_populates="user", cascade="all, delete-orphan")

    contactos: Mapped[List["Contacto"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan"
    )
    help_requests_created: Mapped[list["HelpRequest"]] = relationship(
        "HelpRequest",
        foreign_keys="HelpRequest.user_id",
        back_populates="user",
    )
    help_requests_closed: Mapped[list["HelpRequest"]] = relationship(
        "HelpRequest",
        foreign_keys="HelpRequest.closed_by_id",
        back_populates="closed_by",
) 



    # 👤 Nombre completo calculado (mantiene compatibilidad)
    @property
    def full_name(self) -> str:
        return " ".join(filter(None, [self.nombre, self.apellido_1, self.apellido_2]))
    
    __table_args__ = (
        UniqueConstraint("empresa_id", "email", name="uq_empresa_email"),
    )

