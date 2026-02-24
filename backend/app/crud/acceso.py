# app/crud/acceso.py
from typing import List, Optional
from uuid import UUID
from datetime import datetime

from sqlalchemy.orm import Session
from sqlalchemy import or_

from app.models.acceso import Acceso, EstadoAcceso
from app.schemas.acceso import AccesoCreate, AccesoUpdate


class CRUDAcesso:
    def get(self, db: Session, acceso_id: UUID, empresa_id: UUID) -> Optional[Acceso]:
        return (
            db.query(Acceso)
            .filter(Acceso.id == acceso_id, Acceso.empresa_id == empresa_id)
            .first()
        )

    def search(
        self,
        db: Session,
        empresa_id: UUID,
        *,
        desde: Optional[datetime] = None,
        hasta: Optional[datetime] = None,
        edificio_id: Optional[UUID] = None,
        estado: Optional[EstadoAcceso] = None,
        texto: Optional[str] = None,
    ) -> List[Acceso]:
        q = db.query(Acceso).filter(Acceso.empresa_id == empresa_id)

        if desde:
            q = q.filter(Acceso.fecha_hora_entrada >= desde)
        if hasta:
            q = q.filter(Acceso.fecha_hora_entrada <= hasta)
        if edificio_id:
            q = q.filter(Acceso.edificio_id == edificio_id)
        if estado:
            q = q.filter(Acceso.estado == estado)
        if texto:
            like = f"%{texto}%"
            q = q.filter(
                or_(
                    Acceso.nombre_completo.ilike(like),
                    Acceso.email.ilike(like),
                    Acceso.telefono.ilike(like),
                    Acceso.numero_documento.ilike(like),
                    Acceso.matricula_vehiculo.ilike(like),
                )
            )

        return q.order_by(Acceso.created_at.desc()).all()

    def create(
        self,
        db: Session,
        *,
        empresa_id: UUID,
        created_by: Optional[UUID],
        obj_in: AccesoCreate,
    ) -> Acceso:
        data = obj_in.model_dump(exclude_unset=True)

        acceso = Acceso(
            **data,
            empresa_id=empresa_id,
            created_by_id=created_by,   # FK a user.id
            managed_by_id=created_by,   # de momento lo igualamos
        )

        db.add(acceso)
        db.commit()
        db.refresh(acceso)
        return acceso

    def update(self, db: Session, db_obj: Acceso, obj_in: AccesoUpdate) -> Acceso:
        for field, value in obj_in.model_dump(exclude_unset=True).items():
            # En el schema llega `managed_by` como UUID, pero en el modelo ORM
            # la FK es `managed_by_id` y `managed_by` es una relación.
            if field == "managed_by":
                setattr(db_obj, "managed_by_id", value)
                continue
            setattr(db_obj, field, value)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    def remove(self, db: Session, acceso_id: UUID, empresa_id: UUID) -> Optional[Acceso]:
        obj = self.get(db, acceso_id, empresa_id)
        if not obj:
            return None
        db.delete(obj)
        db.commit()
        return obj


crud_acceso = CRUDAcesso()
