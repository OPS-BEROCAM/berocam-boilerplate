# app/models/session_state.py
from __future__ import annotations
import sqlalchemy as sa
import uuid
import datetime as dt
from typing import Optional
from sqlalchemy import String, Text, DateTime, Index
from sqlalchemy.dialects.mssql import UNIQUEIDENTIFIER, ROWVERSION,DATETIME2
from sqlalchemy import FetchedValue
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from app.models.base import Base
 
class SessionState(Base):
    """
    Snapshot del estado de LangGraph por sesión.

    - `state_json` guarda el dict del estado serializado a JSON.
    - Los metadatos (empresa_id, user_id, canal, lang) son opcionales, útiles para filtrar/depurar.
    - `row_ver` habilita concurrencia optimista en SQL Server.
    """
    __tablename__ = "sesiones"

    # Clave de sesión (debe coincidir con tu session_db.id)
    session_id: Mapped[uuid.UUID] = mapped_column(
        UNIQUEIDENTIFIER, primary_key=True, default=uuid.uuid4
    )

    # Metadatos opcionales para filtrar/depurar
    empresa_id: Mapped[Optional[uuid.UUID]] = mapped_column(UNIQUEIDENTIFIER, nullable=True)
    user_id:   Mapped[Optional[uuid.UUID]] = mapped_column(UNIQUEIDENTIFIER, nullable=True)
    canal:     Mapped[Optional[str]]       = mapped_column(String(30), nullable=True)  # "whatsapp" | "web" | ...
    lang:      Mapped[Optional[str]]       = mapped_column(String(10), default="es")

    # Snapshot JSON (texto)
    state_json: Mapped[str] = mapped_column(Text, nullable=False)

    # Timestamps
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=dt.datetime.utcnow)
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime, default=dt.datetime.utcnow, onupdate=dt.datetime.utcnow
    )

    # Concurrencia optimista (SQL Server: TIMESTAMP/ROWVERSION). Opcional pero recomendado.
    row_ver: Mapped[bytes] = mapped_column(
        ROWVERSION,
        nullable=False,
        server_default=FetchedValue(),      # generado por el servidor en INSERT
        server_onupdate=FetchedValue(),     # regenerado en UPDATE
        info={
            "ignore_type_compare": True,
            "ignore_server_default_compare": True,
        }

    )

    __table_args__ = (
        Index("ix_sesiones_empresa", "empresa_id"),
        Index("ix_sesiones_user", "user_id"),
        Index("ix_sesiones_canal", "canal"),
    )
