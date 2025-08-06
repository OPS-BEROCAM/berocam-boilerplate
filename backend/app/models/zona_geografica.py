from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import String, Time, ForeignKey
from datetime import time
from uuid import UUID, uuid4
from app.models.base import Base
from typing import List

class ZonaGeografica(Base):
    __tablename__ = "zona_geografica"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    empresa_id: Mapped[UUID] = mapped_column(ForeignKey("empresa.id"), nullable=False)
    nombre: Mapped[str] = mapped_column(String(100), nullable=False)
    jornada_inicio: Mapped[time] = mapped_column(Time)
    jornada_fin: Mapped[time] = mapped_column(Time)

    recursos: Mapped[List["Recurso"]] = relationship(back_populates="zona")
    servicios_asignados: Mapped[List["ServicioAsignado"]] = relationship(back_populates="zona")