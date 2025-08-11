from sqlalchemy.orm import Session
from uuid import UUID
from typing import Optional, List

from app.models.empresa import Empresa
from app.schemas.empresa import EmpresaCreate, EmpresaUpdate


class CRUDEmpresa:
    def get_by_id(self, db: Session, id: UUID) -> Optional[Empresa]:
        return db.query(Empresa).filter(Empresa.id == id).first()

    def get_by_dominio(self, db: Session, dominio: str) -> Optional[Empresa]:
        return db.query(Empresa).filter(Empresa.dominio == dominio).first()

    def get_multi(self, db: Session, skip: int = 0, limit: int = 100) -> List[Empresa]:
        return db.query(Empresa).offset(skip).limit(limit).all()

    def create(self, db: Session, empresa_in: EmpresaCreate) -> Empresa:
        empresa = Empresa(**empresa_in.model_dump())
        db.add(empresa)
        db.commit()
        db.refresh(empresa)
        return empresa

    def update(self, db: Session, empresa: Empresa, empresa_in: EmpresaUpdate) -> Empresa:
        for field, value in empresa_in.model_dump(exclude_unset=True).items():
            setattr(empresa, field, value)
        db.commit()
        db.refresh(empresa)
        return empresa

    def remove(self, db: Session, id: UUID) -> Optional[Empresa]:
        empresa = self.get_by_id(db, id)
        if empresa:
            db.delete(empresa)
            db.commit()
        return empresa


crud_empresa = CRUDEmpresa()
