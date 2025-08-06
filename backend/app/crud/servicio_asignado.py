from sqlalchemy.orm import Session
from app.models.servicio_asignado import ServicioAsignado
from app.schemas.servicio_asignado import ServicioAsignadoCreate, ServicioAsignadoUpdate


class CRUDServicioAsignado:
    def get(self, db: Session, id: str):
        return db.query(ServicioAsignado).filter(ServicioAsignado.id == id).first()

    def get_by_empresa(self, db: Session, empresa_id: str):
        return db.query(ServicioAsignado).filter(ServicioAsignado.empresa_id == empresa_id).all()

    def create(self, db: Session, obj_in: ServicioAsignadoCreate):
        db_obj = ServicioAsignado(**obj_in.model_dump())
        db.add(db_obj)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    def update(self, db: Session, db_obj: ServicioAsignado, obj_in: ServicioAsignadoUpdate):
        for field, value in obj_in.model_dump(exclude_unset=True).items():
            setattr(db_obj, field, value)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    def remove(self, db: Session, id: str):
        obj = db.query(ServicioAsignado).get(id)
        if obj:
            db.delete(obj)
            db.commit()
        return obj


crud_servicio_asignado = CRUDServicioAsignado()
