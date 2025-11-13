# app/crud/edificio.py
from typing import List, Optional
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.edificio import Edificio
from app.schemas.edificio import EdificioCreate, EdificioUpdate


class CRUDEdificio:
    def get(self, db: Session, edificio_id: UUID, empresa_id: UUID) -> Optional[Edificio]:
        return (
            db.query(Edificio)
            .filter(Edificio.id == edificio_id, Edificio.empresa_id == empresa_id)
            .first()
        )

    def get_by_empresa(self, db: Session, empresa_id: UUID) -> List[Edificio]:
        return (
            db.query(Edificio)
            .filter(Edificio.empresa_id == empresa_id)
            .order_by(Edificio.nombre.asc())
            .all()
        )

    def create(self, db: Session, empresa_id: UUID, obj_in: EdificioCreate) -> Edificio:
        data = obj_in.model_dump(exclude_unset=True, exclude_none=True)
        edificio = Edificio(**data, empresa_id=empresa_id)
        db.add(edificio)
        db.commit()
        db.refresh(edificio)
        return edificio

    def update(self, db: Session, db_obj: Edificio, obj_in: EdificioUpdate) -> Edificio:
        for field, value in obj_in.model_dump(exclude_unset=True).items():
            setattr(db_obj, field, value)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    def remove(self, db: Session, edificio_id: UUID, empresa_id: UUID) -> Optional[Edificio]:
        obj = self.get(db, edificio_id, empresa_id)
        if not obj:
            return None
        db.delete(obj)
        db.commit()
        return obj


crud_edificio = CRUDEdificio()
