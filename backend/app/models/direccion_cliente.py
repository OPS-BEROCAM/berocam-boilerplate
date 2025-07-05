from __future__ import annotations
from typing import Optional, List, TYPE_CHECKING
from sqlalchemy.orm import Mapped, mapped_column, relationship
from uuid import UUID   # para evitar confusión

from sqlalchemy import String, SmallInteger, ForeignKey
from uuid import uuid4
from app.models import Base

if TYPE_CHECKING:
    from .cliente import Cliente
    from .empresa import Empresa
    from .orden_servicio import OrdenServicio

class DireccionCliente(Base):
    __tablename__ = "direccion_cliente"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)

    # Relación con Cliente
    cliente_id: Mapped[UUID] = mapped_column(ForeignKey("cliente.id"), nullable=False)
    cliente: Mapped["Cliente"] = relationship(back_populates="direcciones")

    # Relación con Empresa
    empresa_id: Mapped[UUID] = mapped_column(ForeignKey("empresa.id"), nullable=False)
    empresa: Mapped["Empresa"] = relationship()

    # Etiqueta libre para identificar la dirección
    etiqueta: Mapped[Optional[str]] = mapped_column(String(120))  # Ej: "Casa", "Oficina"

    # Campos de dirección
    calle: Mapped[Optional[str]] = mapped_column(String(128))
    numero_calle: Mapped[Optional[int]] = mapped_column(SmallInteger)
    referencia: Mapped[Optional[str]] = mapped_column(String(128))
    sector: Mapped[Optional[str]] = mapped_column(String(128))
    poblacion: Mapped[Optional[str]] = mapped_column(String(128))
    provincia: Mapped[Optional[str]] = mapped_column(String(128))
    codigo_postal: Mapped[Optional[str]] = mapped_column(String(20))

    # Relación con órdenes de servicio
    ordenes: Mapped[List["OrdenServicio"]] = relationship(back_populates="direccion")