from __future__ import annotations
from typing import TYPE_CHECKING, Optional, List
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import String, Boolean, ForeignKey, Text
from uuid import UUID, uuid4
from app.models.base import Base

if TYPE_CHECKING:
    from .empresa import Empresa
    from .detalle_orden_servicio import DetalleOrdenServicio

class Servicio(Base):
    __tablename__ = "servicio"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)

    # 🔁 Relación con empresa
    empresa_id: Mapped[UUID] = mapped_column(ForeignKey("empresa.id"), nullable=False)
    empresa: Mapped["Empresa"] = relationship(back_populates="servicios")

    # 🏷️ Descripción del servicio
    nombre: Mapped[str] = mapped_column(String(120), nullable=False)
    descripcion: Mapped[Optional[str]] = mapped_column(Text)

    # 🤖 Reglas interpretables por LLM
    regla_precio: Mapped[Optional[str]] = mapped_column(Text)  # Ej: "10€/m2 si > 50 m2"
    opciones_disponibles: Mapped[Optional[str]] = mapped_column(Text)  # Ej: "Color: blanco, gris, rojo"
    restricciones_cobertura: Mapped[Optional[str]] = mapped_column(Text)  # Ej: "Solo zona centro"
    condiciones_especiales: Mapped[Optional[str]] = mapped_column(Text)  # Ej: "No disponible en festivos"

    activo: Mapped[bool] = mapped_column(Boolean, default=True)

    # 🔁 Relación con detalles de órdenes
    detalles_orden: Mapped[List["DetalleOrdenServicio"]] = relationship(
        back_populates="servicio", cascade="all, delete-orphan"
    )

