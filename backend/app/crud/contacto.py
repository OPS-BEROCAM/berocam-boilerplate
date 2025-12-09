from sqlalchemy.orm import Session
from uuid import UUID

from app.models.contacto import Contacto
from app.schemas.contacto import ContactoCreate, ContactoUpdate

class CRUDContacto:

    def get_contacto(self, db: Session, contacto_id: UUID) -> Contacto | None:
        return db.query(Contacto).filter(Contacto.id == contacto_id).first()

    def get_contactos(self, db: Session, skip: int = 0, limit: int = 100) -> list[Contacto]:
        return db.query(Contacto).offset(skip).limit(limit).all()

    def get_contactos_by_cuenta(self, db: Session, cuenta_id: UUID) -> list[Contacto]:
        return db.query(Contacto).filter(Contacto.cuenta_id == cuenta_id).all()

    def get_contactos_by_user(self, db: Session, user_id: UUID) -> list[Contacto]:
        return db.query(Contacto).filter(Contacto.user_id == user_id).all()

    def create_contacto(self, db: Session, contacto_in: ContactoCreate) -> Contacto:
        data = contacto_in.model_dump()
        contacto = Contacto(**data)
        db.add(contacto)
        db.commit()
        db.refresh(contacto)
        return contacto

    def update_contacto(self, db: Session, contacto: Contacto, contacto_in: ContactoUpdate) -> Contacto:
        for field, value in contacto_in.model_dump(exclude_unset=True).items():
            setattr(contacto, field, value)
        db.commit()
        db.refresh(contacto)
        return contacto

    def delete_contacto(self, db: Session, contacto: Contacto) -> None:
        db.delete(contacto)
        db.commit()
# app/crud/contacto.py  
        return contacto                     
crud_contacto = CRUDContacto()
