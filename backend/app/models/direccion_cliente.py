from __future__ import annotations
from typing import Optional, List, TYPE_CHECKING
from sqlalchemy.orm import Mapped, mapped_column, relationship
from uuid import UUID   # para evitar confusión

from sqlalchemy import String, SmallInteger, ForeignKey, Text
from uuid import uuid4
from app.models import Base

if TYPE_CHECKING:
    from .cliente import Cliente
    from .empresa import Empresa
    from .orden_servicio import OrdenServicio
    from .zona_geografica import ZonaGeografica

class DireccionCliente(Base):
    __tablename__ = "direccion_cliente"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)

    # Relación con Cliente
    cliente_id: Mapped[UUID] = mapped_column(ForeignKey("cliente.id"), nullable=False)
    cliente: Mapped["Cliente"] = relationship(back_populates="direcciones")
    cuenta_id: Mapped[Optional[UUID]] = mapped_column(ForeignKey("cuenta.id"), nullable=True)
    cuenta = relationship("Cuenta")

    # Relación con Empresa
    empresa_id: Mapped[UUID] = mapped_column(ForeignKey("empresa.id"), nullable=False)
    empresa: Mapped["Empresa"] = relationship()

    # Campos de descripción/etiqueta
    descripcion: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    etiqueta: Mapped[Optional[str]] = mapped_column(String(120))  # Ej: "Casa", "Oficina"

    # Campos de dirección
    calle: Mapped[Optional[str]] = mapped_column(String(128))
    numero_calle: Mapped[Optional[int]] = mapped_column(SmallInteger)
    unidad: Mapped[Optional[str]] = mapped_column(String(64))
    nombre_edificio: Mapped[Optional[str]] = mapped_column(String(128))
    referencia: Mapped[Optional[str]] = mapped_column(String(128))
    sector: Mapped[Optional[str]] = mapped_column(String(128))
    poblacion: Mapped[Optional[str]] = mapped_column(String(128))
    provincia: Mapped[Optional[str]] = mapped_column(String(128))
    codigo_postal: Mapped[Optional[str]] = mapped_column(String(20))

    zona_asignada: Mapped[Optional[str]] = mapped_column(
        ForeignKey("zona_geografica.id"),
        nullable=True,
    )
    zona_geografica: Mapped[Optional["ZonaGeografica"]] = relationship()

    # Relación con órdenes de servicio
    ordenes: Mapped[List["OrdenServicio"]] = relationship(back_populates="direccion")
    
    # Relación con cuotas de comunidad
    cuotas = relationship("CuotaComunidad", back_populates="direccion")
