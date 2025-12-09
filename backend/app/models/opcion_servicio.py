# app/models/opcion_servicio.py
from __future__ import annotations
from typing import Optional, List, TYPE_CHECKING
from uuid import UUID, uuid4
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import JSON, String, Boolean, ForeignKey, Text, UniqueConstraint, Integer
from app.models.base import Base

if TYPE_CHECKING:
    from .servicio import Servicio
    from .tipo_servicio_recurso import TipoServicioRecurso  # requisitos por opción
    from .detalle_orden_servicio import DetalleOrdenServicio
    
class OpcionServicio(Base):
    __tablename__ = "opciones_servicio"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    servicio_id: Mapped[UUID] = mapped_column(
        ForeignKey("servicio.id", ondelete="CASCADE"), nullable=False)

    descripcion: Mapped[str] = mapped_column(String(200), nullable=False)
    regla_precio: Mapped[Optional[str]] = mapped_column(Text)
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    orden: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    # 🧮 Fórmula AST compilada para pricing
    pricing_formula_ast: Mapped[dict | None] = mapped_column(
        JSON, nullable=True
    )
    pricing_formula_version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )

    # Frecuencia en días (None o <=0 ⇒ sin recurrencia)
    repetir_cada: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    servicio: Mapped["Servicio"] = relationship("Servicio", back_populates="opciones")

    # relación con requisitos (reusamos la tabla existente tipo_servicio_recurso con nuevo FK)
    requisitos: Mapped[List["TipoServicioRecurso"]] = relationship(
        "TipoServicioRecurso", back_populates="opcion", cascade="all, delete-orphan", passive_deletes=True
    )

    # empareja con DetalleOrdenServicio.opcion_servicio
    detalles: Mapped[List["DetalleOrdenServicio"]] = relationship(
        "DetalleOrdenServicio",
        back_populates="opcion_servicio",
        lazy="selectin",
    )

    __table_args__ = (
        UniqueConstraint("servicio_id", "descripcion", name="uq_opcion_desc_por_servicio"),
    )
    
