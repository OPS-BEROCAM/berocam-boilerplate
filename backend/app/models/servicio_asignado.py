from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import ForeignKey, Integer, Date, Time, Enum, DateTime, Text, Index
from datetime import date, time, datetime
from uuid import UUID, uuid4

from app.models.base import Base
from app.models.zona_geografica import ZonaGeografica
from app.models.orden_servicio import OrdenServicio
import enum


class EstadoValidacion(enum.Enum):
    valido = "valido"
    advertencia = "advertencia"
    conflicto = "conflicto"

class EstadoConfirmacion(enum.Enum):
    pendiente = "pendiente"
    confirmado = "confirmado"
    realizado = "realizado"

class ServicioAsignado(Base):
    __tablename__ = "servicio_asignado"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    empresa_id: Mapped[UUID] = mapped_column(ForeignKey("empresa.id"), nullable=False)
    zona_id: Mapped[UUID] = mapped_column(ForeignKey("zona_geografica.id"), nullable=False)
    tipo_servicio_id: Mapped[UUID] = mapped_column(ForeignKey("servicio.id"), nullable=False)
    opcion_servicio_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("opciones_servicio.id", ondelete="SET NULL"),
        nullable=True,
    )
    fecha: Mapped[Date] = mapped_column(Date)
    hora_inicio: Mapped[Time] = mapped_column(Time)
    # Momento combinado en UTC (fecha + hora_inicio en timezone de la empresa)
    start_utc: Mapped[datetime | None] = mapped_column(
        DateTime, nullable=True, comment="Fecha/hora de inicio en UTC"
    )
    duracion_total: Mapped[int] = mapped_column(Integer)
    estado_validacion: Mapped[EstadoValidacion] = mapped_column(Enum(EstadoValidacion))
    estado_confirmacion: Mapped[EstadoConfirmacion] = mapped_column(Enum(EstadoConfirmacion))
    orden_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("orden_servicio.id"),
        nullable=True,
    )

    # Índice compuesto para acelerar /disponibilidad (empresa/zona/fecha/hora_inicio)
    __table_args__ = (
        Index(
            "ix_servicio_asignado_empresa_zona_fecha_hora_ini",
            "empresa_id",
            "zona_id",
            "fecha",
            "hora_inicio",
        ),
        Index(
            "ix_servicio_asignado_empresa_fecha_hora_ini",
            "empresa_id",
            "fecha",
            "hora_inicio",
        ),
        Index("ix_servicio_asignado_tipo_servicio_id", "tipo_servicio_id"),
        Index("ix_servicio_asignado_orden_id", "orden_id"),
    )

    zona: Mapped["ZonaGeografica"] = relationship(back_populates="servicios_asignados")
    orden: Mapped["OrdenServicio"] = relationship(back_populates="asignaciones")

    # --- Campos para control de QR ---
    qr_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
        comment="Momento en que se verificó correctamente el QR para esta asignación",
    )
    qr_last_value: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="Último valor de QR leído durante la verificación",
    )

    @property
    def orden_codigo(self) -> str | None:
        """Código legible de la orden asociada (OLI-000001, etc.)."""
        if self.orden is None:
            return None
        return getattr(self.orden, "codigo", None)

    @property
    def direccion_servicio(self) -> UUID | None:
        """Dirección asociada a la orden de servicio."""
        if self.orden is None:
            return None
        return self.orden.direccion
