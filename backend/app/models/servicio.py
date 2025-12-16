from __future__ import annotations
from typing import TYPE_CHECKING, Optional, List
from datetime import date
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import String, Boolean, ForeignKey, Text, Date, Integer, Index, JSON
from uuid import UUID, uuid4

from app.models.base import Base

if TYPE_CHECKING:
    from .empresa import Empresa
    from .detalle_orden_servicio import DetalleOrdenServicio
    from .opcion_servicio import OpcionServicio

class Servicio(Base):
    __tablename__ = "servicio"
    __table_args__ = (Index("ix_servicio_empresa_id", "empresa_id"),)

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
    tipo_facturacion: Mapped[Optional[str]] = mapped_column(String(50), default="puntual")
    
    # 📅 Vigencia catálogo
    fecha_inicio: Mapped[Optional[date]] = mapped_column(Date)  # Desde cuándo está disponible
    fecha_fin: Mapped[Optional[date]] = mapped_column(Date)     # Hasta cuándo está disponible
    
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    orden: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    # 🧮 Especificación de parámetros de pricing (a nivel servicio)
    pricing_params: Mapped[dict | None] = mapped_column(
        JSON, nullable=True
    )
    pricing_params_version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    # 🧮 Parámetros adicionales para ajustes post-pricing
    post_pricing_params: Mapped[dict | None] = mapped_column(
        JSON, nullable=True
    )
    # 🧮 Fórmula de ajustes post-pricing (opcional)
    post_pricing_formula: Mapped[dict | None] = mapped_column(
        JSON, nullable=True
    )
    # ⚠️ Inconsistencias detectadas en el rebuild de pricing
    pricing_inconsistencias: Mapped[dict | None] = mapped_column(
        JSON, nullable=True
    )

    # 🔁 Relación con detalles de órdenes
    detalles_orden: Mapped[List["DetalleOrdenServicio"]] = relationship(
        back_populates="servicio", cascade="all, delete-orphan"
    )
    
    # 🔁 Opciones (tramos)
    opciones: Mapped[List["OpcionServicio"]] = relationship(
        back_populates="servicio", cascade="all, delete-orphan", passive_deletes=True
    )
    
