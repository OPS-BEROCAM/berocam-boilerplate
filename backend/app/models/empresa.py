# models/empresa.py

from sqlalchemy.orm import Mapped, mapped_column, relationship
from uuid import UUID   # para evitar confusión

from sqlalchemy import String
from uuid import uuid4
from app.models import Base
from typing import Optional, List

class Empresa(Base):
    __tablename__ = "empresa"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)

    # Slug único para identificación en URLs (ej: "empresa1" en /empresa1/)
    dominio: Mapped[str] = mapped_column(String(100), unique=True, index=True)

    # Información general
    nombre: Mapped[str] = mapped_column(String(120), nullable=False)
    email_contacto: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    telefono: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)



    # Branding / configuración básica
    logo_url: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    color_primario: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)  # Ej: "#0066cc"
    restricciones_generales_cobertura: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    
    # Relaciones con otras entidades
    usuarios: Mapped[List["User"]] = relationship(back_populates="empresa", cascade="all, delete-orphan")
    clientes: Mapped[List["Cliente"]] = relationship(back_populates="empresa", cascade="all, delete-orphan")
    servicios: Mapped[List["Servicio"]] = relationship(back_populates="empresa", cascade="all, delete-orphan")
    direcciones: Mapped[List["DireccionCliente"]] = relationship(back_populates="empresa", cascade="all, delete-orphan")
    ordenes: Mapped[List["OrdenServicio"]] = relationship(back_populates="empresa", cascade="all, delete-orphan")
    detalles_orden: Mapped[List["DetalleOrdenServicio"]] = relationship(back_populates="empresa", cascade="all, delete-orphan")

# --- Configuración Meta ---
    whatsapp_phone_number_id: Mapped[str | None] = mapped_column(String, nullable=True)
    whatsapp_business_account_id: Mapped[str | None] = mapped_column(String, nullable=True)
    whatsapp_access_token: Mapped[str | None] = mapped_column(String, nullable=True)

    facebook_page_id: Mapped[str | None] = mapped_column(String, nullable=True)
    facebook_access_token: Mapped[str | None] = mapped_column(String, nullable=True)

    instagram_account_id: Mapped[str | None] = mapped_column(String, nullable=True)
    instagram_access_token: Mapped[str | None] = mapped_column(String, nullable=True)       