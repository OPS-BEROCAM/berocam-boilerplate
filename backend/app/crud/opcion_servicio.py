from sqlalchemy.orm import Session
from typing import List, Optional
from uuid import UUID
from app.models.opcion_servicio import OpcionServicio
from app.schemas.opcion_servicio import OpcionServicioCreate, OpcionServicioUpdate
from app.models.servicio import Servicio
from app.services.servicio_catalog_readable import invalidate_business_catalog_cache

class CRUDOpcionServicio:
    def get(self, db: Session, id: UUID) -> Optional[OpcionServicio]:
        return db.query(OpcionServicio).filter(OpcionServicio.id == id).first()

    # Listar opciones del servicio -> ORDENADAS
    def get_multi_by_servicio(self, db: Session, servicio_id: UUID) -> List[OpcionServicio]:
        return (
            db.query(OpcionServicio)
              .filter(OpcionServicio.servicio_id == servicio_id)
              .order_by(OpcionServicio.orden.asc(), OpcionServicio.descripcion.asc())
              .all()
        )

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

    # Crear (asegurando orden=0 si no llega)
    def create(self, db: Session, obj_in: OpcionServicioCreate) -> OpcionServicio:
        data = obj_in.model_dump()
        if data.get("orden") is None:
            data["orden"] = 0

        db_obj = OpcionServicio(**data)
        db.add(db_obj)
        db.commit()
        db.refresh(db_obj)
        empresa_id = self._get_empresa_id(db, db_obj.servicio_id)
        if empresa_id:
            invalidate_business_catalog_cache(db, empresa_id)
        return db_obj

    def update(self, db: Session, db_obj: OpcionServicio, obj_in: OpcionServicioUpdate) -> OpcionServicio:
        for field, value in obj_in.model_dump(exclude_unset=True).items():
            setattr(db_obj, field, value)
        db.commit()
        db.refresh(db_obj)
        empresa_id = self._get_empresa_id(db, db_obj.servicio_id)
        if empresa_id:
            invalidate_business_catalog_cache(db, empresa_id)
        return db_obj

    def remove(self, db: Session, id: UUID) -> Optional[OpcionServicio]:
        obj = self.get(db, id)
        empresa_id = self._get_empresa_id(db, obj.servicio_id) if obj else None
        if obj:
            db.delete(obj)
            db.commit()
            if empresa_id:
                invalidate_business_catalog_cache(db, empresa_id)
        return obj

    def _get_empresa_id(self, db: Session, servicio_id: UUID) -> Optional[UUID]:
        """
        Obtiene empresa_id del servicio asociado (evita circularidad o relaciones no cargadas).
        """
        if not servicio_id:
            return None
        # Intentamos vía relación ya cargada si existe en el identity map
        servicio = db.query(Servicio).filter(Servicio.id == servicio_id).first()
        return getattr(servicio, "empresa_id", None)

crud_opcion_servicio = CRUDOpcionServicio()
