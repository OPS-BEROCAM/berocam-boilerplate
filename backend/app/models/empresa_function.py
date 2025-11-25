from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import Boolean, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .llm_function import LlmFunction


from app.models.base import Base


class EmpresaFunction(Base):
    __tablename__ = "empresa_function"

    empresa_id: Mapped[UUID] = mapped_column(
        ForeignKey("empresa.id", ondelete="CASCADE"),
        primary_key=True,
    )
    function_id: Mapped[UUID] = mapped_column(
        ForeignKey("llm_function.id", ondelete="CASCADE"),
        primary_key=True,
    )
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )

    empresa: Mapped["Empresa"] = relationship(  # type: ignore[name-defined]
        back_populates="empresa_functions"
    )
    function: Mapped["LlmFunction"] = relationship(
        "LlmFunction", back_populates="empresa_functions"
    )
