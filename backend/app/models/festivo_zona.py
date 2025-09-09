from __future__ import annotations

from typing import Optional
from uuid import UUID, uuid4
from datetime import date

from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import Date, Boolean, SmallInteger, String, ForeignKey, Index

from app.models import Base


class FestivoZona(Base):
    __tablename__ = "festivo_zona"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)

    # Organización / alcance
    empresa_id: Mapped[UUID] = mapped_column(ForeignKey("empresa.id"), nullable=False)
    # null => aplica a todas las zonas de la empresa
    zona_id: Mapped[Optional[UUID]] = mapped_column(ForeignKey("zona_geografica.id"), nullable=True)

    # A) Fecha concreta (con año)
    fecha: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    # B) Recurrente (mismo día/mes cada año)
    recurrente: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    dia: Mapped[Optional[int]] = mapped_column(SmallInteger, nullable=True)
    mes: Mapped[Optional[int]] = mapped_column(SmallInteger, nullable=True)

    descripcion: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    activo: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    __table_args__ = (
        Index("ix_fz_emp_zona_fecha", "empresa_id", "zona_id", "fecha"),
        Index("ix_fz_emp_zona_rec", "empresa_id", "zona_id", "recurrente", "mes", "dia"),
    )
