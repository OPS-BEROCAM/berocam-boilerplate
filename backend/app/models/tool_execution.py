from __future__ import annotations
import datetime as dt
from typing import Optional
from sqlalchemy import String, Text, DateTime, Index
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base  # tu declarative Base

class ToolExecution(Base):
    __tablename__ = "tool_executions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)

    # Identidad de la ejecución (idempotencia):
    session_id: Mapped[str] = mapped_column(String(36), index=True)  # UUID en str
    tool_call_id: Mapped[str] = mapped_column(String(100))           # lo da el LLM
    tool_name: Mapped[str] = mapped_column(String(200))              # "tool_update_user"

    # Para dedupe semántico:
    fingerprint: Mapped[Optional[str]] = mapped_column(String(100), index=True, nullable=True)
    user_id: Mapped[Optional[str]] = mapped_column(String(36), index=True, nullable=True)

    # Estado y resultado (serializado):
    status: Mapped[str] = mapped_column(String(20), default="running")  # running|ok|error
    result_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Metadatos:
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=dt.datetime.utcnow)
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime, default=dt.datetime.utcnow, onupdate=dt.datetime.utcnow
    )

    __table_args__ = (
        # Clave de idempotencia: una fila por sesión + tool_call_id
        Index("ux_toolexec_session_call", "session_id", "tool_call_id", unique=True),
        Index("ix_toolexec_tool_fingerprint", "tool_name", "fingerprint", "user_id"),    )
