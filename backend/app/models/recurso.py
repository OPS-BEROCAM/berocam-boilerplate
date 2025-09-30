from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import ForeignKey, String, Date
from datetime import date
from uuid import UUID, uuid4
from app.models.base import Base
from typing import List

class Recurso(Base):
    __tablename__ = "recurso"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    empresa_id: Mapped[UUID] = mapped_column(ForeignKey("empresa.id"), nullable=False)
    zona_id: Mapped[UUID] = mapped_column(ForeignKey("zona_geografica.id"), nullable=False)
    nombre: Mapped[str] = mapped_column(String(100), nullable=False)
    tipo_recurso: Mapped[str] = mapped_column(String(100), nullable=False)
    periodo_inicio: Mapped[date] = mapped_column(Date)
    periodo_fin: Mapped[date] = mapped_column(Date)

    zona: Mapped["ZonaGeografica"] = relationship(back_populates="recursos")
    disponibilidades: Mapped[List["RecursoDisponibilidad"]] = relationship(
        "RecursoDisponibilidad",
        back_populates="recurso",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )