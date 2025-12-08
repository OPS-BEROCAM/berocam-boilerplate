# app/models/cuota.py
import enum
from uuid import uuid4, UUID
from datetime import datetime, date

from sqlalchemy import (
    Column,
    DateTime,
    Date,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import relationship

from app.models.base import Base


class EstadoCuota(str, enum.Enum):
    pendiente = "pendiente"
    pagada = "pagada"
    impagada = "impagada"   # vencida / no pagada
    anulada = "anulada"     # opcional, por si se cancela el recibo


class TipoPagoCuota(str, enum.Enum):
    sin_definir = "sin_definir"
    domiciliacion = "domiciliacion"
    transferencia = "transferencia"
    efectivo = "efectivo"
    tarjeta = "tarjeta"
    otro = "otro"


class CuotaComunidad(Base):
    __tablename__ = "cuotas_comunidad"

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)

    # multi-tenant
    empresa_id = Column(
        PG_UUID(as_uuid=True),
        ForeignKey("empresa.id"),  # ⬅ ojo: coincide con __tablename__ = "empresa"
        nullable=False,
        index=True,
    )

    # a qué dirección / propiedad aplica
    direccion_id = Column(
        PG_UUID(as_uuid=True),
        ForeignKey("direccion_cliente.id"),  # ⬅ coincide con __tablename__ = "direccion_cliente"
        nullable=False,
        index=True,
    )

    # propietario de esa dirección en el momento de la cuota
    cliente_id = Column(
        PG_UUID(as_uuid=True),
        ForeignKey("cliente.id"),  # ⬅ coincide con __tablename__ = "cliente"
        nullable=False,
        index=True,
    )
    cuenta_id = Column(
        PG_UUID(as_uuid=True),
        ForeignKey("cuenta.id"),
        nullable=True,
        index=True,
    )
    cuenta = relationship("Cuenta", back_populates="cuotas_cuenta")

    # periodo de la cuota: año + mes
    anio = Column(Integer, nullable=False)
    mes = Column(Integer, nullable=False)  # 1..12

    # opcionalmente fecha de vencimiento (normalmente el día X del mes)
    fecha_vencimiento = Column(Date, nullable=True)

    # información de pago
    estado_pago = Column(
        Enum(EstadoCuota, name="estado_cuota_enum"),
        nullable=False,
        default=EstadoCuota.pendiente,
        index=True,
    )
    fecha_pago = Column(Date, nullable=True)
    tipo_pago = Column(
        Enum(TipoPagoCuota, name="tipo_pago_cuota_enum"),
        nullable=False,
        default=TipoPagoCuota.sin_definir,
    )

    # totales
    importe_total = Column(Numeric(10, 2), nullable=False, default=0)

    # notas libres
    notas = Column(Text, nullable=True)

    # relaciones
    direccion = relationship("DireccionCliente", back_populates="cuotas")
    cliente = relationship("Cliente", back_populates="cuotas")
    lineas = relationship(
        "CuotaComunidadLinea",
        back_populates="cuota",
        cascade="all, delete-orphan",
        order_by="CuotaComunidadLinea.orden",
    )

    created_at = Column(
        DateTime(timezone=True), nullable=False, default=datetime.utcnow
    )
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )

    __table_args__ = (
        # una cuota por dirección/mes/año dentro de la empresa (evita duplicados)
        UniqueConstraint(
            "empresa_id",
            "direccion_id",
            "anio",
            "mes",
            name="uq_cuota_direccion_mes",
        ),
        {
            "sqlite_autoincrement": True,
        },
    )


class CuotaComunidadLinea(Base):
    """
    Línea / concepto de una cuota de comunidad.

    Ejemplo de líneas para una misma cuota:
    - "Cuota ordinaria" 50.00
    - "Fondo de reserva" 10.00
    - "Derrama ascensor" 15.00
    """

    __tablename__ = "cuotas_comunidad_lineas"

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)

    # FK a la cuota principal
    cuota_id = Column(
        PG_UUID(as_uuid=True),
        ForeignKey("cuotas_comunidad.id"),
        nullable=False,
        index=True,
    )

    concepto = Column(String(255), nullable=False)  # p.ej. "Cuota ordinaria"
    descripcion = Column(Text, nullable=True)
    importe = Column(Numeric(10, 2), nullable=False, default=0)

    # para controlar el orden de las líneas al mostrarlas
    orden = Column(Integer, nullable=False, default=0)

    # relación inversa a la cabecera de cuota
    cuota = relationship("CuotaComunidad", back_populates="lineas")
