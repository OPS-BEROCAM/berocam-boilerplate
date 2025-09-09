
from __future__ import annotations
from typing import Optional
from pydantic import BaseModel, EmailStr, field_validator, model_validator

class UpdateUserArgs(BaseModel):

    
    """
    Esquema de entrada para la tool 'tool_update_user'.
    - Incluye validaciones ligeras y normalización.
    - No es el modelo de negocio (ese es UserUpdate). Aquí sólo definimos la 'interfaz' de la tool.
    """
   
    nombre: Optional[str] = None
    apellido_1: Optional[str] = None
    apellido_2: Optional[str] = None
    email: Optional[EmailStr] = None

    @model_validator(mode="after")
    def _at_least_one(self):
        """
        Regla de negocio de cara a la tool:
        - Exigimos que llegue al menos un campo útil (excepto apellido_2, que es informativo).
        """
        if not any([self.nombre, self.apellido_1, self.email,self.apellido_2]):
            raise ValueError("Debes aportar al menos un campo a actualizar (nombre, apellido_1, apellido_2 o email).")
        return self

    @field_validator("nombre", "apellido_1", "apellido_2", mode="before")
    @classmethod
    def _strip(cls, v):
        """
        Normaliza strings: recorta espacios en blanco. Si no es str, lo deja igual.
        """
        return v.strip() if isinstance(v, str) else v
