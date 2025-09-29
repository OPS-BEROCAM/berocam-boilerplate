# app/crud/opcion_servicio.py
from sqlalchemy.orm import Session
from typing import List, Optional
from uuid import UUID
from app.models.opcion_servicio import OpcionServicio
from app.schemas.opcion_servicio import OpcionServicioCreate, OpcionServicioUpdate

class CRUDOpcionServicio:
    def get(self, db: Session, id: UUID) -> Optional[OpcionServicio]:
        return db.query(OpcionServicio).filter(OpcionServicio.id == id).first()

    def get_multi_by_servicio(self, db: Session, servicio_id: UUID) -> List[OpcionServicio]:
        return db.query(OpcionServicio).filter(OpcionServicio.servicio_id == servicio_id).all()

    def get_best_for_recurrencia(self, db: Session, servicio_id: UUID) -> Optional[OpcionServicio]:
        # Tomamos una opción ACTIVA del servicio con mayor repetir_cada (ignorando NULLs)
        return (
            db.query(OpcionServicio)
              .filter(
                  OpcionServicio.servicio_id == servicio_id,
                  OpcionServicio.activo == True,
                  OpcionServicio.repetir_cada.isnot(None),
              )
              .order_by(OpcionServicio.repetir_cada.desc())
              .first()
        )

    def create(self, db: Session, obj_in: OpcionServicioCreate) -> OpcionServicio:
        db_obj = OpcionServicio(**obj_in.model_dump())
        db.add(db_obj)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    def update(self, db: Session, db_obj: OpcionServicio, obj_in: OpcionServicioUpdate) -> OpcionServicio:
        for field, value in obj_in.model_dump(exclude_unset=True).items():
            setattr(db_obj, field, value)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    def remove(self, db: Session, id: UUID) -> Optional[OpcionServicio]:
        obj = self.get(db, id)
        if obj:
            db.delete(obj)
            db.commit()
        return obj

crud_opcion_servicio = CRUDOpcionServicio()
