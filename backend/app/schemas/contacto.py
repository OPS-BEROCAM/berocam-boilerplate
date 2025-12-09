from pydantic import BaseModel, EmailStr, Field, ConfigDict, AliasChoices
from uuid import UUID
from typing import Optional


class ContactoBase(BaseModel):
    """
    Campos comunes para creación, actualización y lectura de un contacto.
    """

    rol: Optional[str] = None
    """
    Rol funcional del contacto dentro de la cuenta (por ejemplo: "administrador", "técnico", "facturación").
    Puede usarse para asignar tareas, responsabilidades o notificaciones específicas.
    """

    telefono: Optional[str] = None
    """
    Teléfono de contacto adicional.
    Aunque este dato también puede estar en el usuario, se permite registrar un teléfono específico del contacto.
    """

    email: Optional[EmailStr] = None
    """
    Correo electrónico del contacto.
    Se permite especificar un email particular si difiere del asociado al usuario.
    """

    principal: bool = False
    """
    Indica si este contacto es el principal dentro de la cuenta.
    Útil para priorizar comunicaciones, facturación o soporte. Solo debería haber uno por cuenta, pero no se fuerza desde el modelo.
    """


class ContactoCreate(ContactoBase):
    """
    Esquema para la creación de un nuevo contacto.
    """

    cuenta_id: UUID = Field(...)
    """
    Identificador de la cuenta a la que se asocia el contacto.
    """

    user_id: UUID
    """
    Identificador del usuario del sistema que representa al contacto.
    Este campo vincula el contacto con un usuario existente.
    """


class ContactoUpdate(ContactoBase):
    """
    Esquema para actualizar parcialmente un contacto.
    Hereda de `ContactoBase` sin campos adicionales, lo que permite modificar rol, email, teléfono y principal.
    """
    model_config = ConfigDict(populate_by_name=True)


class ContactoRead(ContactoBase):
    """
    Esquema de respuesta para la lectura de un contacto.
    Incluye los identificadores y todos los campos relevantes.
    """

    id: UUID
    """
    Identificador único del contacto.
    """

    cuenta_id: UUID
    """
    Identificador de la cuenta asociada.
    """

    user_id: UUID
    """
    Identificador del usuario asociado al contacto.
    """

    model_config = ConfigDict(from_attributes=True)
