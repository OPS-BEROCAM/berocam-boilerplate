from pydantic import BaseModel, ConfigDict, EmailStr, constr
from typing import Optional
from uuid import UUID

class EmpresaBase(BaseModel):
    dominio: constr(min_length=3, max_length=100)
    nombre: str
    email_contacto: Optional[EmailStr] = None
    telefono: Optional[str] = None
    logo_url: Optional[str] = None
    color_primario: Optional[str] = None
    restricciones_generales_cobertura: Optional[str] = None
    whatsapp_phone_number_id: Optional[str] = None
    whatsapp_business_account_id: Optional[str] = None
    whatsapp_access_token: Optional[str] = None
    facebook_page_id: Optional[str] = None
    facebook_access_token: Optional[str] = None
    instagram_account_id: Optional[str] = None
    instagram_access_token: Optional[str] = None

class EmpresaCreate(EmpresaBase):
    pass

class EmpresaUpdate(BaseModel):
    dominio: Optional[constr(min_length=3, max_length=100)] = None  # 👈 Añade esto
    nombre: Optional[str] = None
    email_contacto: Optional[EmailStr] = None
    telefono: Optional[str] = None
    logo_url: Optional[str] = None
    color_primario: Optional[str] = None
    restricciones_generales_cobertura: Optional[str] = None
    whatsapp_phone_number_id: Optional[str] = None
    whatsapp_business_account_id: Optional[str] = None
    whatsapp_access_token: Optional[str] = None
    facebook_page_id: Optional[str] = None
    facebook_access_token: Optional[str] = None
    instagram_account_id: Optional[str] = None
    instagram_access_token: Optional[str] = None
    
class EmpresaOut(EmpresaBase):
    id: UUID

    model_config = ConfigDict(
        from_attributes=True
    )
        
class EmpresaPublicaRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    nombre: str
    dominio: str
    logo_url: Optional[str] = None
    color_primario: Optional[str] = None
