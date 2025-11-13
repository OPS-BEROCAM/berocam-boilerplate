# app/models/edificio.py
from __future__ import annotations

from typing import TYPE_CHECKING, Optional, List
from uuid import UUID, uuid4

from sqlalchemy import String, Text, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from .empresa import Empresa
    from .acceso import Acceso

class Edificio(Base):
    __tablename__ = "edificio"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    empresa_id: Mapped[UUID] = mapped_column(ForeignKey("empresa.id"), nullable=False)

    nombre: Mapped[Optional[str]] = mapped_column(String(200), nullable=False)
    descripcion: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    empresa: Mapped["Empresa"] = relationship(back_populates="edificios")
    accesos: Mapped[List["Acceso"]] = relationship(
        back_populates="edificio", cascade="all, delete-orphan"
    )
    