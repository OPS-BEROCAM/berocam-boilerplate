from pydantic import BaseModel, EmailStr, Field, ConfigDict
from typing import Optional, TYPE_CHECKING
from uuid import UUID
from datetime import date
from enum import Enum
if TYPE_CHECKING:
    from app.schemas.contacto import ContactoCreate  # Importar ContactoCreate solo si es necesario
 
# 🧩 Enum igual que en el modelo
class TipoCliente(str, Enum):
    persona = "persona"
    empresa = "empresa"


# 🧱 Base común (sin empresa_id aquí)
class ClienteBase(BaseModel):
    tipo_documento: Optional[str] = None
    numero_documento: Optional[str] = None
    nacionalidad: Optional[str] = None
    tipo_cliente: Optional[TipoCliente] = None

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


class ClienteUpdate(BaseModel):
    id: UUID
    tipo_documento: Optional[str] = None
    numero_documento: Optional[str] = None
    nacionalidad: Optional[str] = None
    tipo_cliente: Optional[TipoCliente] = None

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
    

# 📥 Para creación (POST)
class ClienteCreate(ClienteBase):
    pass  # no incluimos empresa_id, se inyecta desde la ruta


# 📤 Para respuesta
class ClienteOut(ClienteBase):
    id: UUID
    fecha_alta: date
    empresa_id: UUID
    # Para parsear desde ORM (relación)
    model_config = ConfigDict(from_attributes=True)


class ClienteConContactoCreate(ClienteBase):
    user_id: Optional[UUID] = None