from sqlalchemy.orm import Session
from typing import List, Optional
from uuid import UUID
from app.models.tipo_servicio_recurso import TipoServicioRecurso
from app.models.opcion_servicio import OpcionServicio  # <-- importa la opción
from app.schemas.tipo_servicio_recurso import TipoServicioRecursoCreate, TipoServicioRecursoUpdate


class CRUDTipoServicioRecurso:
    def get(self, db: Session, id: str):
        return db.query(TipoServicioRecurso).filter(TipoServicioRecurso.id == id).first()

    def get_by_opcion(self, db: Session, opcion_servicio_id: UUID) -> List[TipoServicioRecurso]:
        return db.query(TipoServicioRecurso).filter(
            TipoServicioRecurso.opcion_servicio_id == opcion_servicio_id
        ).all()

    # <-- requisitos por tipo de servicio (join con OpcionServicio)
    def get_by_servicio(self, db: Session, servicio_id: UUID) -> List[TipoServicioRecurso]:
        return (
            db.query(TipoServicioRecurso)
            .join(OpcionServicio, TipoServicioRecurso.opcion_servicio_id == OpcionServicio.id)
            .filter(OpcionServicio.servicio_id == servicio_id)
            .all()
        )

    def create(self, db: Session, obj_in: TipoServicioRecursoCreate) -> TipoServicioRecurso:
        db_obj = TipoServicioRecurso(**obj_in.model_dump())
        db.add(db_obj)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    def update(self, db: Session, db_obj: TipoServicioRecurso, obj_in: TipoServicioRecursoUpdate) -> TipoServicioRecurso:
        for field, value in obj_in.model_dump(exclude_unset=True).items():
            setattr(db_obj, field, value)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    def remove(self, db: Session, id: UUID) -> Optional[TipoServicioRecurso]:
        obj = db.get(TipoServicioRecurso, id)
        if not obj:
            return None  # <-- evita borrar None
        db.delete(obj)
        db.commit()
        return obj


crud_tipo_servicio_recurso = CRUDTipoServicioRecurso()
