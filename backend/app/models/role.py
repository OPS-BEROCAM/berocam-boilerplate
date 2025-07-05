from __future__ import annotations  # Permite referencias de tipo adelantadas (forward references)
from typing import TYPE_CHECKING, List
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import Integer, String, ForeignKey
from app.models.base import Base
from uuid import uuid4, UUID

from .base import Base  # Importa la clase Base del modelo (DeclarativeBase)

if TYPE_CHECKING:
    # Importación solo para comprobación de tipos, evita referencia circular en tiempo de ejecución
    from .user import User

class Role(Base):
    __tablename__ = "role"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(50), nullable=False)

    # Relación bidireccional con User (one-to-many). Se usa una cadena para referenciar la clase "User"
    users: Mapped[List["User"]] = relationship(
        "User", 
        back_populates="role"
    )
