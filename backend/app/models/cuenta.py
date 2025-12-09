from __future__ import annotations
from typing import Optional, List, TYPE_CHECKING
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import String, Date, Enum, ForeignKey
from uuid import UUID   # para evitar confusión
from sqlalchemy import Boolean

from datetime import datetime
from uuid import uuid4
from app.models import Base
import enum

if TYPE_CHECKING:
    from .empresa import Empresa
    from .direccion import Direccion
    from .contacto import Contacto

class TipoCuenta(str, enum.Enum):
    persona = "persona"
    empresa = "empresa"

class Cuenta(Base):
    __tablename__ = "cuenta"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)

    tipo_documento: Mapped[Optional[str]] = mapped_column(String(120))
    numero_documento: Mapped[Optional[str]] = mapped_column(String(40), unique=True)
    nacionalidad: Mapped[Optional[str]] = mapped_column(String(120))
    tipo_cuenta: Mapped[Optional[TipoCuenta]] = mapped_column(Enum(TipoCuenta))

    nombre: Mapped[Optional[str]] = mapped_column(String(120))
    apellido_1: Mapped[Optional[str]] = mapped_column(String(128))
    apellido_2: Mapped[Optional[str]] = mapped_column(String(128))
    sexo: Mapped[Optional[str]] = mapped_column(String(20))
    fecha_nacimiento: Mapped[Optional[datetime]] = mapped_column(Date)

    telefono: Mapped[Optional[str]] = mapped_column(String(500))
    email: Mapped[Optional[str]] = mapped_column(String(128))



    fecha_alta: Mapped[datetime] = mapped_column(Date, default=datetime.utcnow)
    fecha_baja: Mapped[Optional[datetime]] = mapped_column(Date)
    factura_oficial: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="0"  # MSSQL usa BIT 0/1
    )

    is_principal: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="0"  # MSSQL usa BIT 0/1
    )



    # 🔁 Empresa a la que pertenece
    empresa_id: Mapped[UUID] = mapped_column(ForeignKey("empresa.id"), nullable=False)
    empresa: Mapped["Empresa"] = relationship(back_populates="cuentas")

    # 🔁 Direcciones
    direcciones: Mapped[List["Direccion"]] = relationship(
        back_populates="cuenta",
        cascade="all, delete-orphan",
        foreign_keys="Direccion.cuenta_id",
    )
    ordenes = relationship(
        "OrdenServicio",
        back_populates="cuenta",
        foreign_keys="OrdenServicio.cuenta_id",
    )

    contactos: Mapped[List["Contacto"]] = relationship(
        back_populates="cuenta",
        cascade="all, delete-orphan",
        foreign_keys="Contacto.cuenta_id",
    )
    
    # 🔁 Cuotas de comunidad
    cuotas_cuenta = relationship(
        "CuotaComunidad",
        back_populates="cuenta",
        foreign_keys="CuotaComunidad.cuenta_id",
    )
