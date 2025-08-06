from typing import Optional, List
from sqlalchemy.orm import Session
from uuid import UUID

from app.models.direccion_cliente import DireccionCliente
from app.schemas.direccion_cliente import (
    DireccionClienteCreate,
    DireccionClienteUpdate,
)


class CRUDDireccionCliente:
    def get(self, db: Session, id: UUID) -> Optional[DireccionCliente]:
        return db.query(DireccionCliente).filter(DireccionCliente.id == id).first()

    def get_multi_by_empresa(self, db: Session, empresa_id: UUID) -> List[DireccionCliente]:
        return db.query(DireccionCliente).filter(DireccionCliente.empresa_id == empresa_id).all()

    def get_multi_by_cliente(self, db: Session, cliente_id: UUID, empresa_id: UUID) -> List[DireccionCliente]:
        return (
            db.query(DireccionCliente)
            .filter(
                DireccionCliente.cliente_id == cliente_id,
                DireccionCliente.empresa_id == empresa_id
            )
            .all()
        )

    def create(self, db: Session,  obj_in: DireccionClienteCreate, empresa_id: UUID) -> DireccionCliente:
        direccion = DireccionCliente(**obj_in.model_dump(), empresa_id=empresa_id  )
        db.add(direccion)
        db.commit()
        db.refresh(direccion)
        return direccion

    def update(
        self, db: Session, db_obj: DireccionCliente, obj_in: DireccionClienteUpdate
    ) -> DireccionCliente:
        for field, value in obj_in.model_dump(exclude_unset=True).items():
            setattr(db_obj, field, value)
        db.add(db_obj)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    def remove(self, db: Session, id: UUID) -> Optional[DireccionCliente]:
        obj = self.get(db, id)
        if obj:
            db.delete(obj)
            db.commit()
        return obj


crud_direccion_cliente = CRUDDireccionCliente()
