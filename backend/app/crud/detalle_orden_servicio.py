from sqlalchemy.orm import Session
from uuid import UUID
from fastapi import HTTPException
from app.models.detalle_orden_servicio import DetalleOrdenServicio
from app.models.orden_servicio import OrdenServicio
from app.models.servicio import Servicio
from app.schemas.detalle_orden_servicio import DetalleOrdenServicioCreate, DetalleOrdenServicioUpdate

class CRUDDetalleOrdenServicio:
    # Crear un nuevo detalle validando integridad y empresa
    def create(self, db: Session, obj_in: DetalleOrdenServicioCreate, empresa_id: UUID) -> DetalleOrdenServicio:
        orden = db.query(OrdenServicio).filter(
            OrdenServicio.id == obj_in.orden_id,
            OrdenServicio.empresa_id == empresa_id
        ).first()
        if not orden:
            raise HTTPException(status_code=400, detail="Orden no válida para esta empresa")

        servicio = db.query(Servicio).filter(
            Servicio.id == obj_in.servicio_id,
            Servicio.empresa_id == empresa_id
        ).first()
        if not servicio:
            raise HTTPException(status_code=400, detail="Servicio no válido para esta empresa")

        detalle = DetalleOrdenServicio(
            orden_id=obj_in.orden_id,
            servicio_id=obj_in.servicio_id,
            descripcion=obj_in.descripcion,
            cantidad=obj_in.cantidad,
            precio_unitario=obj_in.precio_unitario,
            total=obj_in.total,
            empresa_id=empresa_id
        )
        db.add(detalle)
        db.commit()
        db.refresh(detalle)
        return detalle

    # Obtener todos los detalles de una orden
    def get_by_orden(self, db: Session, orden_id: UUID, empresa_id: UUID):
        return db.query(DetalleOrdenServicio).filter(
            DetalleOrdenServicio.orden_id == orden_id,
            DetalleOrdenServicio.empresa_id == empresa_id
        ).all()

    # Actualizar parcialmente un detalle
    def update(self, db: Session, detalle_id: UUID, obj_in: DetalleOrdenServicioUpdate, empresa_id: UUID):
        detalle = db.query(DetalleOrdenServicio).filter(
            DetalleOrdenServicio.id == detalle_id,
            DetalleOrdenServicio.empresa_id == empresa_id
        ).first()
        if not detalle:
            raise HTTPException(status_code=404, detail="Detalle no encontrado")

        for field, value in obj_in.model_dump(exclude_unset=True).items():
            setattr(detalle, field, value)

        db.commit()
        db.refresh(detalle)
        return detalle

    # Eliminar un detalle
    def remove(self, db: Session, detalle_id: UUID, empresa_id: UUID):
        detalle = db.query(DetalleOrdenServicio).filter(
            DetalleOrdenServicio.id == detalle_id,
            DetalleOrdenServicio.empresa_id == empresa_id
        ).first()
        if not detalle:
            raise HTTPException(status_code=404, detail="Detalle no encontrado")

        db.delete(detalle)
        db.commit()

crud_detalle_orden_servicio = CRUDDetalleOrdenServicio()