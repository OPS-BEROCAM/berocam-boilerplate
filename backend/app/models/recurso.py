from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import ForeignKey, String, Date, Boolean, Index
from datetime import date
from uuid import UUID, uuid4
from app.models.base import Base
from app.models.zona_geografica import ZonaGeografica
from app.models.recurso_disponibilidad import RecursoDisponibilidad
from typing import List


class Recurso(Base):
    __tablename__ = "recurso"
    __table_args__ = (
        Index("ix_recurso_empresa_id", "empresa_id"),
        Index("ix_recurso_zona_id", "zona_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    empresa_id: Mapped[UUID] = mapped_column(ForeignKey("empresa.id"), nullable=False)
    zona_id: Mapped[UUID] = mapped_column(ForeignKey("zona_geografica.id"), nullable=False)
    nombre: Mapped[str] = mapped_column(String(100), nullable=False)
    tipo_recurso: Mapped[str] = mapped_column(String(100), nullable=False)
    
    es_persona: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
        comment="True si el recurso es una persona (técnico / responsable)"
    ) 
    
    # teléfono de contacto (WhatsApp) SOLO si es_persona=True
    telefono: Mapped[str | None] = mapped_column(
        String(30),
        nullable=True,
        comment="Teléfono (WhatsApp) del recurso si es persona"
    )
    
    periodo_inicio: Mapped[date] = mapped_column(Date)
    periodo_fin: Mapped[date] = mapped_column(Date)

    zona: Mapped["ZonaGeografica"] = relationship(back_populates="recursos")
    disponibilidades: Mapped[List["RecursoDisponibilidad"]] = relationship(
        "RecursoDisponibilidad",
        back_populates="recurso",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
