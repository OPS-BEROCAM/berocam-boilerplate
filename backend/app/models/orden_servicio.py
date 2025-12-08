from __future__ import annotations

from typing import TYPE_CHECKING, List, Optional
from datetime import datetime
from uuid import UUID, uuid4
import enum

from sqlalchemy import ForeignKey, DateTime, Text, Enum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base
from app.models.recurso import Recurso

if TYPE_CHECKING:
    from .user import User
    from .cliente import Cliente
    from .empresa import Empresa
    from .direccion_cliente import DireccionCliente
    from .detalle_orden_servicio import DetalleOrdenServicio
    from .servicio_asignado import ServicioAsignado


class EstadoOrden(str, enum.Enum):
    pendiente = "pendiente"
    confirmada = "confirmada"
    reagendada = "reagendada"
    cancelada = "cancelada"
    finalizada = "finalizada"


class OrdenServicio(Base):
    __tablename__ = "orden_servicio"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)

    # Relación con el usuario que solicita
    user_id: Mapped[UUID] = mapped_column(ForeignKey("user.id"), nullable=False)
    user: Mapped["User"] = relationship(back_populates="ordenes")

    # Relación con el cliente
    cliente_id: Mapped[UUID] = mapped_column(ForeignKey("cliente.id"), nullable=False)
    cliente: Mapped["Cliente"] = relationship(back_populates="ordenes")
    cuenta_id: Mapped[Optional[UUID]] = mapped_column(ForeignKey("cuenta.id"), nullable=True)
    cuenta = relationship("Cuenta")

    # Relación con la dirección de servicio
    direccion_id: Mapped[UUID] = mapped_column(ForeignKey("direccion_cliente.id"), nullable=False)
    direccion: Mapped["DireccionCliente"] = relationship(back_populates="ordenes")

    # Relación con la empresa
    empresa_id: Mapped[UUID] = mapped_column(ForeignKey("empresa.id"), nullable=False)
    empresa: Mapped["Empresa"] = relationship(back_populates="ordenes")

    # Datos de la orden
    fecha_creacion: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    # Tipar con Enum de Python; SQLAlchemy guardará el valor string
    estado: Mapped[EstadoOrden] = mapped_column(Enum(EstadoOrden), default=EstadoOrden.pendiente)
    observaciones: Mapped[Optional[str]] = mapped_column(Text)

    metodo_pago: Mapped[Optional[str]] = mapped_column(Text)
    resumen: Mapped[Optional[str]] = mapped_column(Text)
    codigo: Mapped[Optional[str]] = mapped_column(Text)
    
    # responsable (recurso persona)
    responsable_recurso_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("recurso.id", ondelete="SET NULL"),
        nullable=True,
    )
    
    # Relación con los servicios solicitados
    detalles: Mapped[List["DetalleOrdenServicio"]] = relationship(
        back_populates="orden",
        cascade="all, delete-orphan"
    )
    # Relación 1-N con la asignaciones
    asignaciones: Mapped[Optional["ServicioAsignado"]] = relationship(
        back_populates="orden",
        uselist=False,
        cascade="all, delete-orphan"
    )
    # Relación con el recurso responsable
    responsable_recurso: Mapped["Recurso | None"] = relationship("Recurso")
