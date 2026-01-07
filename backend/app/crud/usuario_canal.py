from typing import Optional, List
from sqlalchemy.orm import Session
from uuid import UUID
from datetime import datetime

from app.models.usuario_canal import UsuarioCanal
from app.schemas.usuario_canal import UsuarioCanalCreate, UsuarioCanalUpdate


class CRUDUsuarioCanal:
    def get(self, db: Session, id: UUID) -> Optional[UsuarioCanal]:
        return db.query(UsuarioCanal).filter(UsuarioCanal.id == id).first()

    def get_by_user(self, db: Session, user_id: UUID, include_inactivos: bool = False) -> List[UsuarioCanal]:
        query = db.query(UsuarioCanal).filter(UsuarioCanal.user_id == user_id)
        if not include_inactivos:
            query = query.filter(UsuarioCanal.fecha_baja.is_(None))
        return query.all()

    def get_by_empresa_and_canal(
        self, db: Session, empresa_id: UUID, canal: str, canal_id: str, include_inactivos: bool = False
    ) -> Optional[UsuarioCanal]:
        query = db.query(UsuarioCanal).filter(
            UsuarioCanal.empresa_id == empresa_id,
            UsuarioCanal.canal == canal,
            UsuarioCanal.canal_id == canal_id
        )
        if not include_inactivos:
            query = query.filter(UsuarioCanal.fecha_baja.is_(None))
        return query.first()

    def get_by_empresa(self, db: Session, empresa_id: UUID, include_inactivos: bool = False) -> List[UsuarioCanal]:
        query = db.query(UsuarioCanal).filter(UsuarioCanal.empresa_id == empresa_id)
        if not include_inactivos:
            query = query.filter(UsuarioCanal.fecha_baja.is_(None))
        return query.all()

    def find_by_canal_id(
        self, db: Session, empresa_id: UUID, canal_id: str, include_inactivos: bool = False
    ) -> Optional[UsuarioCanal]:
        """
        Busca el primer UsuarioCanal de la empresa que coincida por canal_id,
        independientemente del canal (web/whatsapp/etc.).
        """
        query = db.query(UsuarioCanal).filter(
            UsuarioCanal.empresa_id == empresa_id,
            UsuarioCanal.canal_id == canal_id,
        )
        if not include_inactivos:
            query = query.filter(UsuarioCanal.fecha_baja.is_(None))
        return query.first()

    def create(self, db: Session, obj_in: UsuarioCanalCreate, empresa_id: UUID) -> UsuarioCanal:
        data = obj_in.model_dump()
        data["empresa_id"] = empresa_id
        data["fecha_alta"] = datetime.utcnow()  # <-- asignar fecha de alta
        canal = UsuarioCanal(**data)
        db.add(canal)
        db.commit()
        db.refresh(canal)
        return canal

    def update(self, db: Session, db_obj: UsuarioCanal, obj_in: UsuarioCanalUpdate) -> UsuarioCanal:
        for field, value in obj_in.model_dump(exclude_unset=True).items():
            setattr(db_obj, field, value)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    def remove(self, db: Session, id: UUID) -> Optional[UsuarioCanal]:
        """
        Marcar fecha_baja en lugar de eliminar.
        """
        obj = self.get(db, id)
        if obj and obj.fecha_baja is None:
            obj.fecha_baja = datetime.utcnow()
            db.commit()
            db.refresh(obj)
        return obj


crud_usuario_canal = CRUDUsuarioCanal()
