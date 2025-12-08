from pydantic import BaseModel, EmailStr
from uuid import UUID
from typing import Optional


class ContactoBase(BaseModel):
    """
    Campos comunes para creación, actualización y lectura de un contacto.
    """

    rol: Optional[str] = None
    """
    Rol funcional del contacto dentro del cliente (por ejemplo: "administrador", "técnico", "facturación").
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
    Indica si este contacto es el principal dentro del cliente.
    Útil para priorizar comunicaciones, facturación o soporte. Solo debería haber uno por cliente, pero no se fuerza desde el modelo.
    """


class ContactoCreate(ContactoBase):
    """
    Esquema para la creación de un nuevo contacto.
    """

    cliente_id: UUID
    """
    Identificador del cliente al que se asocia el contacto.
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


class ContactoRead(ContactoBase):
    """
    Esquema de respuesta para la lectura de un contacto.
    Incluye los identificadores y todos los campos relevantes.
    """

    id: UUID
    """
    Identificador único del contacto.
    """

    cliente_id: UUID
    """
    Identificador del cliente asociado.
    """

    user_id: UUID
    """
    Identificador del usuario asociado al contacto.
    """
