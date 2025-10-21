from sqlalchemy.orm import Session
from app.models.recurso import Recurso
from app.schemas.recurso import RecursoCreate, RecursoUpdate
from uuid import UUID


class CRUDRecurso:
    def get(self, db: Session, id: str):
        return db.query(Recurso).filter(Recurso.id == id).first()

    def get_by_empresa(self, db: Session, empresa_id: str):
        return (
            db.query(Recurso)
            .filter(Recurso.empresa_id == empresa_id)
            .order_by(Recurso.zona_id.asc(),Recurso.nombre.asc())  # o .desc() para descendente
            .all()
        )
    def create(self, db: Session, obj_in: RecursoCreate, empresa_id: UUID):
        db_obj = Recurso(**obj_in.model_dump(), empresa_id=empresa_id)
        db.add(db_obj)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    def update(self, db: Session, db_obj: Recurso, obj_in: RecursoUpdate):
        for field, value in obj_in.model_dump(exclude_unset=True).items():
            setattr(db_obj, field, value)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    def remove(self, db: Session, id: str):
        obj = db.get(Recurso, id)
        if obj:
            db.delete(obj)
            db.commit()
        return obj


crud_recurso = CRUDRecurso()
