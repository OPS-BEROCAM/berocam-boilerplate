from __future__ import annotations
from typing import TYPE_CHECKING, Optional
from sqlalchemy.orm import Mapped, mapped_column, relationship
from uuid import UUID  # para evitar confusión

from sqlalchemy import Float, Integer, ForeignKey,String, Index
from uuid import uuid4
from app.models.base import Base

if TYPE_CHECKING:
    from .orden_servicio import OrdenServicio
    from .servicio import Servicio
    from .opcion_servicio import OpcionServicio
    from .empresa import Empresa

class DetalleOrdenServicio(Base):
    __tablename__ = "detalle_orden_servicio"
    __table_args__ = (
        Index("ix_detalle_orden_servicio_empresa_id", "empresa_id"),
        Index("ix_detalle_orden_servicio_orden_id", "orden_id"),
        Index("ix_detalle_orden_servicio_servicio_id", "servicio_id"),
        Index("ix_detalle_orden_servicio_opcion_servicio_id", "opcion_servicio_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)

    # 🔁 Orden a la que pertenece
    orden_id: Mapped[UUID] = mapped_column(ForeignKey("orden_servicio.id"), nullable=False)
    orden: Mapped["OrdenServicio"] = relationship(back_populates="detalles")
    
    descripcion: Mapped[str] = mapped_column(String(1024), nullable=True)


    # 🔁 Servicio solicitado
    servicio_id: Mapped[UUID] = mapped_column(ForeignKey("servicio.id"), nullable=False)
    servicio: Mapped["Servicio"] = relationship(back_populates="detalles_orden")

    # opción/tramo elegido (nullable)
    opcion_servicio_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("opciones_servicio.id"),
        nullable=True
    )

    # 🔁 Empresa (denormalización para trazabilidad)
    empresa_id: Mapped[UUID] = mapped_column(ForeignKey("empresa.id"), nullable=False)
    empresa: Mapped["Empresa"] = relationship(back_populates="detalles_orden")

    # 📦 Datos concretos de la solicitud
    cantidad: Mapped[int] = mapped_column(Integer, default=1)
    precio_unitario: Mapped[float] = mapped_column(Float, default=0.0)
    total: Mapped[float] = mapped_column(Float, default=0.0)
    
    # Relación opcional para devolver la opción expandida
    opcion_servicio: Mapped[Optional["OpcionServicio"]] = relationship(lazy="joined")
