from sqlalchemy.orm import Session
from uuid import UUID

from app.models.contacto import Contacto
from app.schemas.contacto import ContactoCreate, ContactoUpdate

class CRUDContacto:

    def get_contacto(db: Session, contacto_id: UUID) -> Contacto | None:
        """
        Recupera un contacto por su ID.

        Args:
            db (Session): Sesión de base de datos.
            contacto_id (UUID): ID único del contacto.

        Returns:
            Contacto | None: Instancia del contacto si existe, o None si no se encuentra.
        """
        return db.query(Contacto).filter(Contacto.id == contacto_id).first()


    def get_contactos(db: Session, skip: int = 0, limit: int = 100) -> list[Contacto]:
        """
        Devuelve una lista paginada de todos los contactos.

        Args:
            db (Session): Sesión de base de datos.
            skip (int): Número de registros a omitir (paginación).
            limit (int): Número máximo de registros a devolver.

        Returns:
            list[Contacto]: Lista de contactos.
        """
        return db.query(Contacto).offset(skip).limit(limit).all()


    def get_contactos_by_cliente(db: Session, cliente_id: UUID) -> list[Contacto]:
        """
        Devuelve todos los contactos asociados a un cliente.

        Args:
            db (Session): Sesión de base de datos.
            cliente_id (UUID): ID del cliente.

        Returns:
            list[Contacto]: Lista de contactos asociados a ese cliente.
        """
        return db.query(Contacto).filter(Contacto.cliente_id == cliente_id).all()


    def get_contactos_by_user(db: Session, user_id: UUID) -> list[Contacto]:
        """
        Devuelve todos los contactos asociados a un usuario del sistema.

        Args:
            db (Session): Sesión de base de datos.
            user_id (UUID): ID del usuario.

        Returns:
            list[Contacto]: Lista de contactos asignados a ese usuario.
        """
        return db.query(Contacto).filter(Contacto.user_id == user_id).all()


    def create_contacto(db: Session, contacto_in: ContactoCreate) -> Contacto:
        """
        Crea un nuevo contacto en la base de datos.

        Args:
            db (Session): Sesión de base de datos.
            contacto_in (ContactoCreate): Datos del nuevo contacto.

        Returns:
            Contacto: Instancia del contacto creado.
        """
        contacto = Contacto(**contacto_in.dict())
        db.add(contacto)
        db.commit()
        db.refresh(contacto)
        return contacto


    def update_contacto(db: Session, contacto: Contacto, contacto_in: ContactoUpdate) -> Contacto:
        """
        Actualiza un contacto existente con nuevos datos.

        Args:
            db (Session): Sesión de base de datos.
            contacto (Contacto): Objeto original a modificar.
            contacto_in (ContactoUpdate): Nuevos valores.

        Returns:
            Contacto: Instancia del contacto actualizada.
        """
        for field, value in contacto_in.dict(exclude_unset=True).items():
            setattr(contacto, field, value)

        db.commit()
        db.refresh(contacto)
        return contacto


    def delete_contacto(db: Session, contacto: Contacto) -> None:
        """
        Elimina un contacto de la base de datos.

        Args:
            db (Session): Sesión de base de datos.
            contacto (Contacto): Instancia del contacto a eliminar.

        Returns:
            None
        """
        db.delete(contacto)
        db.commit()
crud_contacto = CRUDContacto()