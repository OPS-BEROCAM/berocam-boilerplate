from pydantic import BaseModel, EmailStr
from typing import Optional, TYPE_CHECKING
from uuid import UUID
from datetime import date
from enum import Enum

# ─────────────────────────────────────────────
# Compatibilidad Pydantic v1 / v2
# ─────────────────────────────────────────────
try:
    from pydantic import field_validator  # v2
except ImportError:  # pragma: no cover - compat pydantic v1
    field_validator = None
    from pydantic import validator as _validator

if TYPE_CHECKING:
    from app.schemas.contacto import ContactoCreate



# ─────────────────────────────────────────────
# Enum
# ─────────────────────────────────────────────
from app.core.enums.cuenta import TipoCuenta



# ─────────────────────────────────────────────
# Base común
# ─────────────────────────────────────────────
class CuentaBase(BaseModel):
    tipo_documento: Optional[str] = None
    numero_documento: Optional[str] = None
    nacionalidad: Optional[str] = None

    # 👈 SIEMPRE Enum (no str)
    tipo_cuenta: Optional[TipoCuenta] = None

    nombre: Optional[str] = None
    apellido_1: Optional[str] = None
    apellido_2: Optional[str] = None
    sexo: Optional[str] = None
    fecha_nacimiento: Optional[date] = None

    telefono: Optional[str] = None
    email: Optional[EmailStr] = None

    fecha_baja: Optional[date] = None
    factura_oficial: Optional[bool] = False
    is_principal: Optional[bool] = False

    # ───────── Normalización segura ─────────
    if field_validator:
        @field_validator("tipo_cuenta", mode="before")
        def _coerce_tipo_cuenta(cls, v):
            if v is None or isinstance(v, TipoCuenta):
                return v
            return TipoCuenta(str(v).lower())
    else:
        @_validator("tipo_cuenta", pre=True)
        def _coerce_tipo_cuenta(cls, v):
            if v is None or isinstance(v, TipoCuenta):
                return v
            return TipoCuenta(str(v).lower())

    class Config:
        use_enum_values = True     # Enum → "empresa"
        from_attributes = True     # ORM → schema


# ─────────────────────────────────────────────
# Update (PUT / PATCH)
# ─────────────────────────────────────────────
class CuentaUpdate(BaseModel):
    id: UUID

    tipo_documento: Optional[str] = None
    numero_documento: Optional[str] = None
    nacionalidad: Optional[str] = None
    tipo_cuenta: Optional[TipoCuenta] = None

    nombre: Optional[str] = None
    apellido_1: Optional[str] = None
    apellido_2: Optional[str] = None
    sexo: Optional[str] = None
    fecha_nacimiento: Optional[date] = None

    telefono: Optional[str] = None
    email: Optional[EmailStr] = None

    fecha_alta: date
    empresa_id: UUID

    fecha_baja: Optional[date] = None
    factura_oficial: Optional[bool] = False
    is_principal: Optional[bool] = False

    class Config:
        use_enum_values = True
        from_attributes = True


# ─────────────────────────────────────────────
# Create (POST)
# ─────────────────────────────────────────────
class CuentaCreate(CuentaBase):
    """
    No incluye empresa_id: se inyecta desde la ruta
    """
    pass


# ─────────────────────────────────────────────
# Output (response)
# ─────────────────────────────────────────────
class CuentaOut(CuentaBase):
    id: UUID
    fecha_alta: date
    empresa_id: UUID

    class Config:
        use_enum_values = True
        from_attributes = True


# ─────────────────────────────────────────────
# Create + Contacto
# ─────────────────────────────────────────────
class CuentaConContactoCreate(CuentaBase):
    user_id: Optional[UUID] = None

    class Config:
        use_enum_values = True
        from_attributes = True
