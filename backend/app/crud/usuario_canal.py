from typing import Optional, List
from sqlalchemy.orm import Session
from uuid import UUID

from app.models.usuario_canal import UsuarioCanal
from app.schemas.usuario_canal import UsuarioCanalCreate, UsuarioCanalUpdate


class CRUDUsuarioCanal:
    def get(self, db: Session, id: UUID) -> Optional[UsuarioCanal]:
        return db.query(UsuarioCanal).filter(UsuarioCanal.id == id).first()

    def get_by_user(self, db: Session, user_id: UUID) -> List[UsuarioCanal]:
        return db.query(UsuarioCanal).filter(UsuarioCanal.user_id == user_id).all()

    def get_by_empresa_and_canal(self, db: Session, empresa_id: UUID, canal: str, canal_id: str) -> Optional[UsuarioCanal]:
        return db.query(UsuarioCanal).filter(
            UsuarioCanal.empresa_id == empresa_id,
            UsuarioCanal.canal == canal,
            UsuarioCanal.canal_id == canal_id
        ).first()

    def get_by_empresa(self, db: Session, empresa_id: UUID) -> List[UsuarioCanal]:
        return db.query(UsuarioCanal).filter(UsuarioCanal.empresa_id == empresa_id).all()

    def create(self, db: Session, obj_in: UsuarioCanalCreate, empresa_id: UUID) -> UsuarioCanal:
        data = obj_in.dict()
        data["empresa_id"] = empresa_id  # inyección segura desde el router
        canal = UsuarioCanal(**data)
        db.add(canal)
        db.commit()
        db.refresh(canal)
        return canal

    def update(self, db: Session, db_obj: UsuarioCanal, obj_in: UsuarioCanalUpdate) -> UsuarioCanal:
        for field, value in obj_in.dict(exclude_unset=True).items():
            setattr(db_obj, field, value)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    def remove(self, db: Session, id: UUID) -> Optional[UsuarioCanal]:
        obj = self.get(db, id)
        if obj:
            db.delete(obj)
            db.commit()
        return obj


crud_usuario_canal = CRUDUsuarioCanal()