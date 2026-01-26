# models/empresa.py

from sqlalchemy.orm import Mapped, mapped_column, relationship
from uuid import UUID   # para evitar confusión
from typing import TYPE_CHECKING, Optional, List
from sqlalchemy import String, Integer, Boolean
from sqlalchemy.dialects.mssql import VARCHAR
from uuid import uuid4
from app.models import Base
from typing import Optional, List

if TYPE_CHECKING:
    from .role import Role
    from .empresa import Empresa
    from .usuario_canal import UsuarioCanal
    from .item import Item
    from .orden_servicio import OrdenServicio
    from .help_request import HelpRequest
    from .contacto import Contacto
    from .user import User
    from .cuenta import Cuenta
    from .servicio import Servicio
    from .direccion import Direccion
    from .detalle_orden_servicio import DetalleOrdenServicio   
    from .prompt_blocks import PromptBlock
    from .edificio import Edificio
    from .acceso import Acceso
    from .empresa_function import EmpresaFunction
    

class Empresa(Base):
    __tablename__ = "empresa"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)

    # Slug único para identificación en URLs (ej: "empresa1" en /empresa1/)
    dominio: Mapped[str] = mapped_column(String(100), unique=True, index=True)

    # Información general
    nombre: Mapped[str] = mapped_column(String(120), nullable=False)
    email_contacto: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    telefono: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    timezone: Mapped[str] = mapped_column(String(50), nullable=False, server_default="UTC")



    # Branding / configuración básica
    logo_url: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    color_primario: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)  # Ej: "#0066cc"
    info_general: Mapped[Optional[str]] = mapped_column(VARCHAR(None), nullable=True)
    
    # Relaciones con otras entidades
    usuarios: Mapped[List["User"]] = relationship(back_populates="empresa", cascade="all, delete-orphan")
    cuentas: Mapped[List["Cuenta"]] = relationship(back_populates="empresa", cascade="all, delete-orphan")
    servicios: Mapped[List["Servicio"]] = relationship(back_populates="empresa", cascade="all, delete-orphan")
    direcciones: Mapped[List["Direccion"]] = relationship(back_populates="empresa", cascade="all, delete-orphan")
    ordenes: Mapped[List["OrdenServicio"]] = relationship(back_populates="empresa", cascade="all, delete-orphan")
    detalles_orden: Mapped[List["DetalleOrdenServicio"]] = relationship(back_populates="empresa", cascade="all, delete-orphan")
    help_requests: Mapped[list["HelpRequest"]] = relationship(back_populates="empresa")
     # Relación con bloques de prompt
    prompt_blocks: Mapped[list["PromptBlock"]] = relationship(
        back_populates="empresa",
        cascade="all, delete-orphan"
    )
    edificios: Mapped[list["Edificio"]] = relationship(
        back_populates="empresa",
        cascade="all, delete-orphan",
    )
    accesos: Mapped[list["Acceso"]] = relationship(
        back_populates="empresa",
        cascade="all, delete-orphan",
    )

# --- Configuración Meta ---
    whatsapp_phone_number_id: Mapped[str | None] = mapped_column(String, nullable=True)
    whatsapp_business_account_id: Mapped[str | None] = mapped_column(String, nullable=True)
    whatsapp_access_token: Mapped[str | None] = mapped_column(String, nullable=True)
    # Plantilla por empresa para confirmación de reserva
    whatsapp_template_confirm_name: Mapped[str | None] = mapped_column(String, nullable=True)  # p.ej. "orden_confirmacion_es"
    whatsapp_template_confirm_lang: Mapped[str | None] = mapped_column(String, nullable=True)  # p.ej. "es"
    # Plantilla por empresa para gestión de acceso
    whatsapp_template_access_name: Mapped[str | None] = mapped_column(String, nullable=True) # p.ej. "acceso_confirmacion_es"
    whatsapp_template_access_lang: Mapped[str | None] = mapped_column(String, nullable=True) # p.ej. "es"

    facebook_page_id: Mapped[str | None] = mapped_column(String, nullable=True)
    facebook_access_token: Mapped[str | None] = mapped_column(String, nullable=True)

    instagram_account_id: Mapped[str | None] = mapped_column(String, nullable=True)
    instagram_access_token: Mapped[str | None] = mapped_column(String, nullable=True)       

    # 👇 relación inversa hacia EmpresaFunction
    empresa_functions: Mapped[List["EmpresaFunction"]] = relationship(
        back_populates="empresa",
        cascade="all, delete-orphan",
    )
    
     # 🌐 Idioma por defecto de la empresa (es, en, fr...)
    default_language: Mapped[str] = mapped_column(
        String(5),
        nullable=False,
        server_default="es", 
    )

    # Configuración de correo (por empresa)
    smtp_host: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    smtp_port: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    smtp_user: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    smtp_password: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    smtp_tls: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    smtp_ssl: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    emails_from_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    emails_from_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    debug_email_copy: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    # Credenciales Microsoft Graph (opcionales por empresa)
    microsoft_client_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    microsoft_client_secret: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    microsoft_tenant_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
