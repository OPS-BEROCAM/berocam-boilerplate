from __future__ import annotations
from datetime import datetime
from uuid import uuid4, UUID
from typing import Optional
from .base import Base
from typing import TYPE_CHECKING, List
    
from sqlalchemy import String, ForeignKey,DateTime, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship
 

if TYPE_CHECKING:
    # Importación solo para comprobación de tipos, evita referencia circular en tiempo de ejecución
    from .user import User

class Item(Base):
    __tablename__ = "item"
    __table_args__ = (Index("ix_item_owner_id", "owner_id"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[Optional[str]] = mapped_column(String(1024), default=None)
    status: Mapped[Optional[str]] = mapped_column(String(255), default=None)
    comments: Mapped[Optional[str]] = mapped_column(String(255), default=None)
    
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("user.id"))
    owner: Mapped["User"] = relationship(back_populates="items")
 # Marca de tiempo de creación
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
