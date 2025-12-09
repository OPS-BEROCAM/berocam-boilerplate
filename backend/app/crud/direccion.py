from typing import Optional, List
from sqlalchemy.orm import Session
from uuid import UUID

from app.models.direccion import Direccion
from app.schemas.direccion import (
    DireccionCreate,
    DireccionUpdate,
)


class CRUDDireccion:
    def get(self, db: Session, id: UUID) -> Optional[Direccion]:
        return db.query(Direccion).filter(Direccion.id == id).first()

    def get_multi_by_empresa(self, db: Session, empresa_id: UUID) -> List[Direccion]:
        return db.query(Direccion).filter(Direccion.empresa_id == empresa_id).all()

    def get_multi_by_cuenta(self, db: Session, cuenta_id: UUID, empresa_id: UUID) -> List[Direccion]:
        return (
            db.query(Direccion)
            .filter(
                Direccion.cuenta_id == cuenta_id,
                Direccion.empresa_id == empresa_id
            )
            .all()
        )

    def create(self, db: Session,  obj_in: DireccionCreate, empresa_id: UUID) -> Direccion:
        direccion = Direccion(**obj_in.model_dump(), empresa_id=empresa_id  )
        db.add(direccion)
        db.commit()
        db.refresh(direccion)
        return direccion

    def update(
        self, db: Session, db_obj: Direccion, obj_in: DireccionUpdate
    ) -> Direccion:
        for field, value in obj_in.model_dump(exclude_unset=True).items():
            setattr(db_obj, field, value)
        db.add(db_obj)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    def remove(self, db: Session, id: UUID) -> Optional[Direccion]:
        obj = self.get(db, id)
        if obj:
            db.delete(obj)
            db.commit()
        return obj


crud_direccion = CRUDDireccion()
