from __future__ import annotations
from datetime import datetime, date, time
from typing import Optional
from uuid import UUID, uuid4
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import String, Text, Boolean, Date, Time, ForeignKey, DateTime
from app.models import Base

class ScheduledEvent(Base):
    __tablename__ = "scheduled_event"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)

    # Cuándo disparar
    run_date: Mapped[Date] = mapped_column(Date, nullable=False)     # fecha (YYYY-MM-DD)
    run_time: Mapped[Optional[Time]] = mapped_column(Time, nullable=True)  # hora opcional

    # Qué es
    event_type: Mapped[str] = mapped_column(String(50), nullable=False)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("user.id"), nullable=False)

    # Carga útil libre (JSON/string con {orden_id, url, texto…})
    payload: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Estado
    sent: Mapped[bool] = mapped_column(Boolean, default=False)
    sent_at: Mapped[Optional[datetime]] = mapped_column(nullable=True)

    empresa_id: Mapped[UUID] = mapped_column(ForeignKey("empresa.id"), nullable=False)
    empresa = relationship("Empresa")
    
    # Persistir acción usuario
    user_action: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)     # "confirm", "cancel", "modify"
    action_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    action_channel: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)  # "email", "whatsapp"
