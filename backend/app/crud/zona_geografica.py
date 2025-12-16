from sqlalchemy.orm import Session
from app.models.zona_geografica import ZonaGeografica
from app.schemas.zona_geografica import ZonaGeograficaCreate, ZonaGeograficaUpdate
from uuid import UUID
from app.services.servicio_catalog_readable import invalidate_business_catalog_cache

class CRUDZonaGeografica:
    def get(self, db: Session, id: UUID):
        return db.query(ZonaGeografica).filter(ZonaGeografica.id == id).first()

    def get_multi(self, db: Session, empresa_id: UUID):
        return db.query(ZonaGeografica).filter(ZonaGeografica.empresa_id == empresa_id).all()

    def create(self, db: Session, obj_in: ZonaGeograficaCreate, empresa_id: UUID):
        db_obj = ZonaGeografica(**obj_in.model_dump(), empresa_id=empresa_id)
        db.add(db_obj)
        db.commit()
        db.refresh(db_obj)
        invalidate_business_catalog_cache(db, empresa_id)
        return db_obj

    def update(self, db: Session, db_obj: ZonaGeografica, obj_in: ZonaGeograficaUpdate):
        for field, value in obj_in.model_dump(exclude_unset=True).items():
            setattr(db_obj, field, value)
        db.commit()
        db.refresh(db_obj)
        invalidate_business_catalog_cache(db, db_obj.empresa_id)
        return db_obj

    def remove(self, db: Session, id: str):
        obj = db.get(ZonaGeografica, id)
        empresa_id = obj.empresa_id if obj else None
        if obj:
            db.delete(obj)
            db.commit()
            if empresa_id:
                invalidate_business_catalog_cache(db, empresa_id)
        return obj


crud_zona_geografica = CRUDZonaGeografica()
