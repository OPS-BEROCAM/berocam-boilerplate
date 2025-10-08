
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy import String, DateTime, text

class Base(DeclarativeBase):
    pass

class WhatsappDedupe(Base):
    __tablename__ = "whatsapp_dedupe"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)  # wamid
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=False),
        server_default=text("SYSUTCDATETIME()"),  # SQL Server/Azure SQL
        nullable=False,
    )
