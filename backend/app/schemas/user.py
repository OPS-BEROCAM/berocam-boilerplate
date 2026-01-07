import uuid
from pydantic import BaseModel, EmailStr, Field
from typing import Optional, List


# Base común para usuario
class UserBase(BaseModel):
    # email opcional para permitir altas con teléfono; el campo sigue validando formato si viene.
    email: Optional[EmailStr] = Field(default=None, max_length=255)
    is_active: bool = True
    role_id: Optional[uuid.UUID] = None
    nombre: Optional[str] = None
    apellido_1: Optional[str] = None
    apellido_2: Optional[str] = None
    telefono_contacto: Optional[str] = None
    # 🌐 Idioma preferido de la interfaz
    language: str = Field(default="es", max_length=5)


# Esquema para creación de usuarios
class UserCreate(UserBase):
    password: str = Field(..., min_length=8, max_length=40)


# Esquema para registro (por usuarios públicos)
class UserRegister(BaseModel):
    email: Optional[EmailStr] = Field(..., max_length=255)
    password: str = Field(..., min_length=8, max_length=40)
    nombre: Optional[str] = None
    apellido_1: Optional[str] = None
    apellido_2: Optional[str] = None
    role_id: Optional[uuid.UUID] = None
    telefono_contacto: Optional[str] = None
    # 🌐 idioma opcional en el registro
    language: Optional[str] = Field(default="es", max_length=5)



# Esquema para actualizar cualquier campo del usuario
class UserUpdate(BaseModel):
    email: Optional[EmailStr] = Field(default=None, max_length=255)
    password: Optional[str] = Field(default=None, min_length=8, max_length=40)
    nombre: Optional[str] = None
    apellido_1: Optional[str] = None
    apellido_2: Optional[str] = None
    telefono_contacto: Optional[str] = None
    role_id: Optional[uuid.UUID] = None
    is_active: Optional[bool] = True
    language: Optional[str] = Field(default=None, max_length=5)



# Esquema específico para que un usuario edite sus datos
class UserUpdateMe(BaseModel):
    email: Optional[EmailStr] = None
    nombre: Optional[str] = None
    apellido_1: Optional[str] = None
    apellido_2: Optional[str] = None
    telefono_contacto: Optional[str] = None
    is_active: Optional[bool] = True
    language: Optional[str] = Field(default=None, max_length=5)

# Esquema para actualizar solo el idioma (lo usaremos en /users/me/language)
class UserLanguageUpdate(BaseModel):
    language: str = Field(..., min_length=2, max_length=5)

# Esquema para actualizar contraseña
class UpdatePassword(BaseModel):
    current_password: str = Field(..., min_length=8, max_length=40)
    new_password: str = Field(..., min_length=8, max_length=40)


# Esquema público (salida), incluye campos calculados y derivados
class UserPublic(UserBase):
    id: uuid.UUID
    role_name: Optional[str] = None
    dominio: Optional[str] = None
    full_name: Optional[str] = None  # <- calculado en el backend
    nombre: Optional[str] = None
    apellido_1: Optional[str] = None
    apellido_2: Optional[str] = None


# Lista paginada de usuarios
class UsersPublic(BaseModel):
    data: List[UserPublic]
    count: int


# Token y autenticación
class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class TokenPayload(BaseModel):
    sub: Optional[str] = None
    exp: Optional[int] = None


# Esquema para nueva contraseña con token
class NewPassword(BaseModel):
    token: str
    new_password: str = Field(..., min_length=8, max_length=40)


# Respuesta genérica con mensaje
class Message(BaseModel):
    message: str
