from sqlalchemy.orm import Session
from app.models.tipo_servicio_recurso import TipoServicioRecurso
from app.schemas.tipo_servicio_recurso import TipoServicioRecursoCreate, TipoServicioRecursoUpdate


class CRUDTipoServicioRecurso:
    def get(self, db: Session, id: str):
        return db.query(TipoServicioRecurso).filter(TipoServicioRecurso.id == id).first()

    def get_by_servicio(self, db: Session, tipo_servicio_id: str):
        return db.query(TipoServicioRecurso).filter(
            TipoServicioRecurso.tipo_servicio_id == tipo_servicio_id
        ).all()

    def create(self, db: Session, obj_in: TipoServicioRecursoCreate):
        db_obj = TipoServicioRecurso(**obj_in.model_dump())
        db.add(db_obj)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    def update(self, db: Session, db_obj: TipoServicioRecurso, obj_in: TipoServicioRecursoUpdate):
        for field, value in obj_in.model_dump(exclude_unset=True).items():
            setattr(db_obj, field, value)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    def remove(self, db: Session, id: str):
        obj = db.query(TipoServicioRecurso).get(id)
        if obj:
            db.delete(obj)
            db.commit()
        return obj


crud_tipo_servicio_recurso = CRUDTipoServicioRecurso()
