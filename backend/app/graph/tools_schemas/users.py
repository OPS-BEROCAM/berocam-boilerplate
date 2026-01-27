
from __future__ import annotations
from typing import Optional, Literal,Any
from pydantic import BaseModel, EmailStr, field_validator, model_validator, Field   

class UpdateUserArgs(BaseModel):
    """
    Esquema de entrada para la tool 'tool_update_user'.
    - Incluye validaciones ligeras y normalización.
    - No es el modelo de negocio (ese es UserUpdate). Aquí sólo definimos la 'interfaz' de la tool.
    """

     # Discriminador: obliga a que esta tool se use para 'user'
    entity: Literal["user"] = Field(
        description="Discriminador obligatorio. Debe ser 'user'."
    )

    nombre: str = Field(
        ...,
        description="Nombre del usuario. Puede ser usado para actualizar el registro.",
        label = "Nombre",
    )
    apellido_1: str = Field(
        ...,
        label = "Primer apellido",
        description="Primer apellido del usuario."
    )
    apellido_2: Optional[str] = Field(
        default=None,
        label = "Segundo apellido",
        description="Segundo apellido del usuario, si aplica."
    )
    email: Optional[EmailStr] = Field(
        ...,
        description="Correo electrónico válido del usuario.",
        label = "email",
        format= "correo electrónico"
        
    )
    telefono_contacto: Optional[str] = Field(
        default=None,
        description="Número de teléfono de contacto del usuario.",
        label="telefono",
        format="tel"
    )
    refs: Optional[dict[str, Any]] = Field(default=None, exclude=True)


    @model_validator(mode="after")
    def _at_least_one(self):
        """
        Regla de negocio de cara a la tool:
        - Exigimos que llegue al menos un campo útil (excepto apellido_2, que es informativo).
        """
        if not any([self.nombre, self.apellido_1, self.email, self.apellido_2, self.telefono_contacto]):
            raise ValueError(
                "Debes aportar al menos un campo a actualizar (nombre, apellido_1, apellido_2, email o telefono)."
            )
        return self

    @field_validator("nombre", "apellido_1", "email", "telefono_contacto", mode="before")
    @classmethod
    def _non_empty(cls, v):
        v = v.strip() if isinstance(v, str) else v
        if not v:
            raise ValueError("Campo obligatorio y no puede estar vacío.")
        return v
