from sqlalchemy.orm import Session
from uuid import uuid4
from typing import Optional
from sqlalchemy.exc import IntegrityError
from fastapi import HTTPException

from app.crud import crud_usuario_canal, create_user
from app.models.usuario_canal import UsuarioCanal, CanalAcceso
from app.models.user import User
from app.crud.role import get_default_role
from app.schemas.usuario_canal import UsuarioCanalCreate
from app.schemas.user import UserCreate
from uuid import UUID


def get_or_create_usuario_canal(
    db: Session,
    empresa_id: UUID,
    canal: CanalAcceso,
    canal_id: str,
    user_id: Optional[UUID] = None
) -> UsuarioCanal:
    """
    Obtiene un UsuarioCanal existente o lo crea si no existe.
    Si no hay user_id, crea un User 'anónimo' asociado a la empresa.
    """
      
    uc = crud_usuario_canal.get_by_empresa_and_canal(db, empresa_id, canal, canal_id)
    if uc:
        
        return uc

    if not user_id:
        # Creamos un User 'anónimo'
        new_user = UserCreate(
            id=uuid4(),
            email=canal_id if canal == 'web' else None,
            telefono_contacto=None if canal == 'web' else canal_id,
            empresa_id=empresa_id,
            role_id=get_default_role(db),
            password=canal_id,  # No se usará, pero requiere un valor
            is_active=True
        )
        try:
            created_user = create_user(session=db, user_create=new_user, empresa_id=empresa_id)
            user_id = created_user.id
        except IntegrityError as e:
            db.rollback()
            msg = str(getattr(e, "orig", e))
            if "2627" in msg or "2601" in msg or "UNIQUE" in msg.upper() or "duplicate" in msg.lower():
                # Correo ya usado por otro usuario: devolvemos error controlado al chat.
                raise HTTPException(
                    status_code=400,
                    detail="El correo que has indicado ya está registrado. Usa otro correo distinto."
                )
            raise

    uc_create = UsuarioCanalCreate(
        user_id=user_id,
        canal=canal,
        canal_id=canal_id
    )
    
    return crud_usuario_canal.create(db, uc_create, empresa_id)


def get_user_by_canal(
    db: Session,
    empresa_id: UUID,
    canal: CanalAcceso,
    canal_id: str
) -> Optional[User]:
    """
    Devuelve el User asociado a un canal específico.
    """
    uc = crud_usuario_canal.get_by_empresa_and_canal(db, empresa_id, canal, canal_id)
    return uc.user if uc else None


def link_usuario_canal_a_user(
    db: Session,
    empresa_id: UUID,
    canal: CanalAcceso,
    canal_id: str,
    user_id: UUID
) -> UsuarioCanal:
    """
    Vincula un canal a un usuario existente. Si el canal no existe, lo crea.
    """
    uc = crud_usuario_canal.get_by_empresa_and_canal(db, empresa_id, canal, canal_id)
    if uc:
        if uc.user_id != user_id:
            uc.user_id = user_id
            db.commit()
            db.refresh(uc)
        return uc

    uc_create = UsuarioCanalCreate(
        user_id=user_id,
        canal=canal,
        canal_id=canal_id
    )
    return crud_usuario_canal.create(db, uc_create, empresa_id)
