from __future__ import annotations
from typing import Optional
from uuid import UUID, uuid4
from datetime import time

from sqlalchemy import ForeignKey, Integer, Boolean, Time, UniqueConstraint, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base 

class RecursoDisponibilidad(Base):
    __tablename__ = "recurso_disponibilidad"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    empresa_id: Mapped[UUID] = mapped_column(ForeignKey("empresa.id"), nullable=False)
    recurso_id: Mapped[UUID] = mapped_column(ForeignKey("recurso.id", ondelete="CASCADE"), nullable=False)

    # 0 = lunes ... 6 = domingo (usar datetime.date.weekday())
    dia_semana: Mapped[int] = mapped_column(Integer, nullable=False)
    habil: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    hora_inicio: Mapped[Optional[time]] = mapped_column(Time, nullable=True)
    hora_fin: Mapped[Optional[time]] = mapped_column(Time, nullable=True)

    recurso: Mapped["Recurso"] = relationship("Recurso", back_populates="disponibilidades")

    __table_args__ = (
        UniqueConstraint("recurso_id", "dia_semana", name="uq_recurso_dia"),
        Index("ix_recurso_disponibilidad_empresa_recurso", "empresa_id", "recurso_id"),
    )
