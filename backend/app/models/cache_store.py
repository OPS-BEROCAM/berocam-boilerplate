# app/models/cache_store.py
from datetime import datetime
from typing import Optional
from sqlalchemy import String

from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base

class CacheStore(Base):
    __tablename__ = "cache_store"

    key: Mapped[str] = mapped_column(String(255), primary_key=True, index=True)
    value: Mapped[str] = mapped_column( nullable=False)  # si puede ser grande, usar TEXT o NVARCHAR(MAX)
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow, nullable=False)
    expires_at: Mapped[Optional[datetime]] = mapped_column(nullable=True)