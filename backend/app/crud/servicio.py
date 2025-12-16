from sqlalchemy.orm import Session
from typing import List, Optional
from uuid import UUID
from app.models.servicio import Servicio
from app.schemas.servicio import ServicioCreate, ServicioUpdate
from app.services.servicio_catalog_readable import invalidate_business_catalog_cache

class CRUDServicio:
    # Obtener servicio por ID
    def get(self, db: Session, id: UUID) -> Optional[Servicio]:
        return db.query(Servicio).filter(Servicio.id == id).first()

    # Listar todos los servicios de una empresa -> ORDENADOS
    def get_multi_by_empresa(self, db: Session, empresa_id: UUID) -> List[Servicio]:
        return (
            db.query(Servicio)
              .filter(Servicio.empresa_id == empresa_id)
              .order_by(Servicio.orden.asc(), Servicio.nombre.asc())
              .all()
        )

    # Crear nuevo servicio (asegurando orden=0 si no llega)
    def create(self, db: Session, obj_in: ServicioCreate, empresa_id: UUID) -> Servicio:
        data = obj_in.model_dump()
        if data.get("orden") is None:
            data["orden"] = 0
        if not data.get("tipo_facturacion"):
            data["tipo_facturacion"] = "puntual"

        db_obj = Servicio(**data, empresa_id=empresa_id)
        db.add(db_obj)
        db.commit()
        db.refresh(db_obj)
        invalidate_business_catalog_cache(db, empresa_id)
        return db_obj

    # Actualizar un servicio existente
    def update(self, db: Session, db_obj: Servicio, obj_in: ServicioUpdate) -> Servicio:
        payload = obj_in.model_dump(exclude_unset=True)
        if "tipo_facturacion" in payload and not payload.get("tipo_facturacion"):
            payload["tipo_facturacion"] = "puntual"
        for field, value in payload.items():
            setattr(db_obj, field, value)
        db.commit()
        db.refresh(db_obj)
        invalidate_business_catalog_cache(db, db_obj.empresa_id)
        return db_obj

    # Borrar servicio por ID
    def remove(self, db: Session, id: UUID) -> Optional[Servicio]:
        obj = self.get(db, id)
        empresa_id = obj.empresa_id if obj else None
        if obj:
            db.delete(obj)
            db.commit()
            if empresa_id:
                invalidate_business_catalog_cache(db, empresa_id)
        return obj

crud_servicio = CRUDServicio()
