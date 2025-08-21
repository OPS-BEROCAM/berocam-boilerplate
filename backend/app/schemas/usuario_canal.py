from pydantic import BaseModel, Field, ConfigDict

from uuid import UUID
from enum import Enum
from datetime import datetime   
from typing import Optional


# Enum restringido para canales soportados
class CanalAcceso(str, Enum):
    whatsapp = "whatsapp"
    facebook = "facebook"
    instagram = "instagram"
    web = "web"


# Base común de campos
class UsuarioCanalBase(BaseModel):
    canal: CanalAcceso
    canal_id: str = Field(..., max_length=128)


# Para crear un canal: no se incluye empresa_id (se inyecta desde el router)
class UsuarioCanalCreate(UsuarioCanalBase):
    user_id: UUID


# Para actualizar: todo opcional
class UsuarioCanalUpdate(BaseModel):
    canal: Optional[CanalAcceso] = None
    canal_id: Optional[str] = Field(None, max_length=128)
    fecha_baja: Optional[datetime] = None  # opcional, para desactivar canal



# Para respuesta de lectura
class UsuarioCanalRead(UsuarioCanalBase):
    id: UUID
    user_id: UUID
    empresa_id: UUID
    fecha_alta: datetime
    fecha_baja: Optional[datetime] = None
    model_config = ConfigDict(
        from_attributes=True
    )