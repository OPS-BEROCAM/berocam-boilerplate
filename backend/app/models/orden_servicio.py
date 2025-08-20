from __future__ import annotations
from typing import TYPE_CHECKING, List, Optional
from sqlalchemy.orm import Mapped, mapped_column, relationship
import enum
from sqlalchemy import ForeignKey, String, DateTime, Text, Enum
from uuid import UUID   # para evitar confusión

from datetime import datetime
from uuid import uuid4
from app.models.base import Base

if TYPE_CHECKING:
    from .user import User
    from .cliente import Cliente
    from .empresa import Empresa
    from .direccion_cliente import DireccionCliente
    from .detalle_orden_servicio import DetalleOrdenServicio
    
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

    # Relación con la dirección de servicio
    direccion_id: Mapped[UUID] = mapped_column(ForeignKey("direccion_cliente.id"), nullable=False)
    direccion: Mapped["DireccionCliente"] = relationship(back_populates="ordenes")

    # Relación con la empresa
    empresa_id: Mapped[UUID] = mapped_column(ForeignKey("empresa.id"), nullable=False)
    empresa: Mapped["Empresa"] = relationship(back_populates="ordenes")

    # Datos de la orden
    fecha_creacion: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    estado: Mapped[str] = mapped_column(Enum(EstadoOrden), default=EstadoOrden.pendiente)  # pendiente, confirmada, reagendada, cancelada, finalizada
    observaciones: Mapped[Optional[str]] = mapped_column(Text)

    # Relación con los servicios solicitados
    detalles: Mapped[List["DetalleOrdenServicio"]] = relationship(
        back_populates="orden", cascade="all, delete-orphan"
    )

    asignacion: Mapped[Optional["ServicioAsignado"]] = relationship(
        back_populates="orden",
        uselist=False,
        cascade="all, delete-orphan"
    )