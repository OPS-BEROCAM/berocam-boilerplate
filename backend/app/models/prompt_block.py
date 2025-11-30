# app/models/prompt_block.py
from __future__ import annotations

from typing import Optional
from uuid import uuid4, UUID
from datetime import datetime

from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import (
    String,
    Integer,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    text,
)
from app.models.base import Base
from typing import TYPE_CHECKING, List

if TYPE_CHECKING:
    # Importación solo para comprobación de tipos, evita referencia circular en tiempo de ejecución
    from .empresa import Empresa


# Valores válidos para tipo de bloque de prompt
PB_KINDS = (
    "system_core",
    "style",
    "tactical",
    "service_catalog",
    "tools_catalog",
    "system_extra",
)


class PromptBlock(Base):
    """
    Almacena un fragmento de prompt parametrizable por empresa, agente y locale.

    Ejemplos de kind:
      - system_core: reglas fijas del agente
      - style: tono/comunicación
      - tactical: heurísticas de decisión/actuación
      - service_catalog: conocimiento del negocio del tenant
      - tools_catalog: JSON de herramientas disponibles del tenant
      - system_extra: añade reglas específicas sobre system_core

    Lookup:
      Si empresa_id = NULL → bloque base (genérico para todos los tenants)
      Si empresa_id = X     → bloque específico de ese tenant

    Dimensiones clave:
      - empresa_id: tenant
      - pattern: grafo/langraph asociado (define nº de agentes y slots)
      - agent: tipo de agente (orchestrator, knowledge, tools, ...)
      - kind: tipo de bloque dentro del agente
      - locale: variante de idioma (si aplica)
    """
    __tablename__ = "prompt_block"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)

    # Tenant propietario del bloque (NULL = bloque base genérico)
    empresa_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("empresa.id"),
        nullable=True,
    )

    # Tipo de bloque (system_core, style, tactical, ...)
    kind: Mapped[str] = mapped_column(String(40), nullable=False)

    # Agente lógico (orchestrator, knowledge, tools, ...) – puede ser NULL para legacy
    agent: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)

    # Patrón/langraph asociado (define el grafo y nº de agentes)
    pattern: Mapped[str] = mapped_column(
        String(80),
        nullable=False,
        default="default",
    )

    # Procedimiento asociado (flujo/slot concreto dentro del patrón)
    procedimiento: Mapped[str] = mapped_column(
        String(80),
        nullable=False,
        default="default",
    )

    # Locale específico del bloque (ej. "es-DO", "es", None)
    locale: Mapped[Optional[str]] = mapped_column(String(16))

    # Permite versionado manual del bloque (por si hay rollback)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    # Nombre humano de la versión (ej. "Baseline", "Tono formal v2")
    version_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)

    # Comentario de la versión (qué se cambió y por qué)
    version_comment: Mapped[Optional[str]] = mapped_column(
        String(400),
        nullable=True,
    )

    # Estado de aprobación (flujo borrador -> aprobado -> activo)
    is_approved: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )

    # Soft enable/disable para lookup (solo una activa por combinación)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Orden relativo dentro del prompt del agente
    order_index: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )

    # Contenido del bloque de prompt (texto o JSON según kind)
    content: Mapped[str] = mapped_column()

    # Auditoría
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
    )

    # Relación inversa con Empresa
    empresa: Mapped[Optional["Empresa"]] = relationship(
        back_populates="prompt_blocks"
    )

    __table_args__ = (
        # Índice optimizado para búsquedas por empresa/agent/kind/locale/version
        Index(
            "IX_prompt_block_lookup",
            "empresa_id",
            "agent",
            "pattern",
            "procedimiento",
            "kind",
            "is_active",
            "locale",
            "version",
            "updated_at",
        ),
        # Una sola versión activa por combinación (empresa_id, agent, kind, locale)
        # (índice único filtrado: solo rows con is_active = 1)
        Index(
            "UX_prompt_block_active",
            "empresa_id",
            "agent",
            "pattern",
            "procedimiento",
            "kind",
            "locale",
            unique=True,
            mssql_where=text("is_active = 1"),
        ),
        # Unicidad versión por combinación (empresa_id, agent, kind, locale, version)
        Index(
            "UX_prompt_block_version",
            "empresa_id",
            "agent",
            "pattern",
            "procedimiento",
            "kind",
            "locale",
            "version",
            unique=True,
        ),
    )
