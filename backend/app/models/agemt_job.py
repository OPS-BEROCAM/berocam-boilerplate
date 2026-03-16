from __future__ import annotations

import uuid
import json
from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.dialects.mssql import UNIQUEIDENTIFIER
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class AgentJob(Base):
    """Persistencia mínima del trabajo asíncrono (estado + trazabilidad)."""

    __tablename__ = "agent_job"
    __table_args__ = {"schema": "dbo"}

    # Identificación del job
    job_id: Mapped[uuid.UUID] = mapped_column(UNIQUEIDENTIFIER, primary_key=True, default=uuid.uuid4)

    # Contexto multitenant
    empresa_id: Mapped[uuid.UUID] = mapped_column(UNIQUEIDENTIFIER, nullable=False, index=True)
    dominio: Mapped[str] = mapped_column(String(200), nullable=False)
    canal: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)

    # Clave de conversación para serialización
    session_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    request_json: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default=lambda: json.dumps({}, ensure_ascii=False),
    )

    # Estado del procesamiento
    status: Mapped[str] = mapped_column(String(16), nullable=False)  # queued|processing|done|failed|canceled
    attempt: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    # Error de ejecución (si aplica)
    error_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Tiempos de ejecución
    created_at_utc: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    started_at_utc: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    finished_at_utc: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    # Trazabilidad opcional
    trace_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    correlation_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
