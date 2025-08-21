from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import ForeignKey, Integer, String
from uuid import UUID, uuid4
from app.models.base import Base

class TipoServicioRecurso(Base):
    __tablename__ = "tipo_servicio_recurso"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tipo_servicio_id: Mapped[UUID] = mapped_column(ForeignKey("servicio.id"), nullable=False)
    duracion: Mapped[int] = mapped_column(Integer)
    buffer: Mapped[int] = mapped_column(Integer)
    tipo_recurso: Mapped[str] = mapped_column(String(100))
    cantidad: Mapped[int] = mapped_column(Integer)