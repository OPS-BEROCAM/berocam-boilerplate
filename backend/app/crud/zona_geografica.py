from sqlalchemy.orm import Session
from app.models.zona_geografica import ZonaGeografica
from app.schemas.zona_geografica import ZonaGeograficaCreate, ZonaGeograficaUpdate

class CRUDZonaGeografica:
    def get(self, db: Session, id: str):
        return db.query(ZonaGeografica).filter(ZonaGeografica.id == id).first()

    def get_multi(self, db: Session, empresa_id: str):
        return db.query(ZonaGeografica).filter(ZonaGeografica.empresa_id == empresa_id).all()

    def create(self, db: Session, obj_in: ZonaGeograficaCreate):
        db_obj = ZonaGeografica(**obj_in.model_dump())
        db.add(db_obj)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    def update(self, db: Session, db_obj: ZonaGeografica, obj_in: ZonaGeograficaUpdate):
        for field, value in obj_in.model_dump(exclude_unset=True).items():
            setattr(db_obj, field, value)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    def remove(self, db: Session, id: str):
        obj = db.query(ZonaGeografica).get(id)
        if obj:
            db.delete(obj)
            db.commit()
        return obj


crud_zona_geografica = CRUDZonaGeografica()
