from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, String
from sqlalchemy.dialects.mssql import UNIQUEIDENTIFIER
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class AgentLock(Base):
    """Lock por (empresa_id, session_id) para evitar ejecución concurrente de la misma sesión."""

    __tablename__ = "agent_lock"
    __table_args__ = {"schema": "dbo"}

    empresa_id: Mapped[uuid.UUID] = mapped_column(UNIQUEIDENTIFIER, primary_key=True)
    session_id: Mapped[str] = mapped_column(String(128), primary_key=True)

    owner_id: Mapped[uuid.UUID] = mapped_column(UNIQUEIDENTIFIER, nullable=False)
    locked_until_utc: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    updated_at_utc: Mapped[datetime] = mapped_column(DateTime, nullable=False)
