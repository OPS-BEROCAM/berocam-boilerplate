# app/models/acceso.py
from __future__ import annotations

from typing import TYPE_CHECKING, Optional
from uuid import UUID, uuid4
from datetime import datetime
import enum

from sqlalchemy import (
    String,
    Integer,
    Boolean,
    DateTime,
    ForeignKey,
    Enum,
    Index,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from .empresa import Empresa
    from .edificio import Edificio
    from .direccion import Direccion
    from .user import User


class EstadoAcceso(str, enum.Enum):
    pendiente = "pendiente"
    activo = "activo"
    consumido = "consumido"
    cancelado = "cancelado"
    expirado = "expirado"


class Acceso(Base):
    __tablename__ = "acceso"
    __table_args__ = (
        Index("ix_acceso_direccion_id", "direccion_id"),
        Index("ix_acceso_created_by", "created_by"),
        Index("ix_acceso_managed_by", "managed_by"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)

    empresa_id: Mapped[UUID] = mapped_column(ForeignKey("empresa.id"), nullable=False)
    edificio_id: Mapped[UUID] = mapped_column(ForeignKey("edificio.id"), nullable=False)
    direccion_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("direccion.id"), nullable=True
    )

    nombre_completo: Mapped[str] = mapped_column(String(200), nullable=False)
    email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    telefono: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    numero_documento: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)

    enviar_autorizado: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    matricula_vehiculo: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    num_acompanantes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    fecha_hora_entrada: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    fecha_hora_salida: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    margen_entrada: Mapped[int] = mapped_column(Integer, nullable=False, default=0)  # min
    margen_salida: Mapped[int] = mapped_column(Integer, nullable=False, default=0)   # min

    estado: Mapped[EstadoAcceso] = mapped_column(
        Enum(EstadoAcceso, name="estado_acceso_enum"),
        nullable=False,
        default=EstadoAcceso.pendiente,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.utcnow
    )
    modified_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    created_by_id: Mapped[Optional[UUID]] = mapped_column(
        "created_by",                     # nombre REAL de la columna en la tabla
        ForeignKey("user.id"),
        nullable=True,
    )
    managed_by_id: Mapped[Optional[UUID]] = mapped_column(
        "managed_by",                     # nombre REAL de la columna en la tabla
        ForeignKey("user.id"),
        nullable=True,
    )

    # relaciones
    empresa: Mapped["Empresa"] = relationship(back_populates="accesos")
    edificio: Mapped["Edificio"] = relationship(back_populates="accesos")
    direccion: Mapped[Optional["Direccion"]] = relationship()

    created_by: Mapped[Optional["User"]] = relationship(
        foreign_keys=[created_by_id],
        lazy="joined",
        # back_populates="accesos_creados",  # si lo defines en User
    )
    managed_by: Mapped[Optional["User"]] = relationship(
        foreign_keys=[managed_by_id],
        lazy="joined",
        # back_populates="accesos_gestionados",
    )
