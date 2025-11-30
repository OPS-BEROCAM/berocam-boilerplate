from pydantic import BaseModel, Field, ConfigDict, EmailStr, constr, field_validator
from typing import Optional, List
from uuid import UUID

LANG_CHOICES = {"es", "en", "fr"}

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
    default_language: str = Field("es", max_length=5)

    @field_validator("default_language")
    @classmethod
    def validate_default_language(cls, v: str) -> str:
        v = (v or "es").lower()
        if v not in LANG_CHOICES:
            raise ValueError("invalid_language")
        return v
    
class EmpresaCreate(EmpresaBase):
    pass

class EmpresaUpdate(BaseModel):
    dominio: Optional[constr(min_length=3, max_length=100)] = None 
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
    default_language: Optional[str] = Field(None, max_length=5)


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
    default_language: str = "es"
    
class EmpresaFunctionsOut(BaseModel):
    empresa_id: UUID
    function_codes: List[str]  
    menu_entries: List[str]  
