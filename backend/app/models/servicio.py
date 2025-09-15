from __future__ import annotations
from typing import TYPE_CHECKING, Optional, List
from datetime import date
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import String, Boolean, ForeignKey, Text, Date, Integer
from uuid import UUID, uuid4
from app.models.base import Base

if TYPE_CHECKING:
    from .empresa import Empresa
    from .detalle_orden_servicio import DetalleOrdenServicio
    from .opcion_servicio import OpcionServicio

class Servicio(Base):
    __tablename__ = "servicio"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)

    # 🔁 Relación con empresa
    empresa_id: Mapped[UUID] = mapped_column(ForeignKey("empresa.id"), nullable=False)
    empresa: Mapped["Empresa"] = relationship(back_populates="servicios")

    # 🏷️ Descripción del servicio
    nombre: Mapped[str] = mapped_column(String(120), nullable=False)
    descripcion: Mapped[Optional[str]] = mapped_column(Text)

    # 🗺️ Cobertura / condiciones
    restricciones_cobertura: Mapped[Optional[str]] = mapped_column(Text)  # Ej: "Solo zona centro"
    condiciones_especiales: Mapped[Optional[str]] = mapped_column(Text)  # Ej: "No disponible en festivos"
    
    # 📅 Vigencia catálogo
    fecha_inicio: Mapped[Optional[date]] = mapped_column(Date)  # Desde cuándo está disponible
    fecha_fin: Mapped[Optional[date]] = mapped_column(Date)     # Hasta cuándo está disponible
    
    activo: Mapped[bool] = mapped_column(Boolean, default=True)

    # frecuencia en días (None o <=0 ⇒ sin recurrencia)
    repetir_cada: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    # 🔁 Relación con detalles de órdenes
    detalles_orden: Mapped[List["DetalleOrdenServicio"]] = relationship(
        back_populates="servicio", cascade="all, delete-orphan"
    )
    
    # 🔁 Opciones (tramos)
    opciones: Mapped[List["OpcionServicio"]] = relationship(
        back_populates="servicio", cascade="all, delete-orphan", passive_deletes=True
    )

