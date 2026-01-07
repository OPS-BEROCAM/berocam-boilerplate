from collections.abc import Generator
from typing import Annotated
import jwt
from fastapi import Path
from app.models.empresa import Empresa
from fastapi import Depends, HTTPException,Form, status
from fastapi.security import OAuth2PasswordBearer
from fastapi import Request

from jwt.exceptions import InvalidTokenError
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core import security
from app.core.security import is_admin, is_platform_admin
from app.core.config import settings
from app.core.db import SessionLocal  # asumiendo que usas SessionLocal como factory
from app.models import User
from app.schemas import TokenPayload, ChatRequest
from app.crud import crud_empresa
from jwt.exceptions import InvalidTokenError
from app.utils.logger import logger

# OAuth2 setup
reusable_oauth2 = OAuth2PasswordBearer(
    tokenUrl=f"/login/access-token"
)


# Dependency que devuelve una sesión SQLAlchemy
def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# Tipos para inyectar dependencias
SessionDep = Annotated[Session, Depends(get_db)]
TokenDep = Annotated[str, Depends(reusable_oauth2)]

from typing import Optional
# Obtener el usuario actual a partir del token, sin excepción si no hay token
def get_current_user_optional(
    session: SessionDep,
    request: Request,
) :
    # Leer manualmente el token desde el header Authorization
    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.lower().startswith("bearer "):
        return None

    token = auth_header[7:]  # Quita "Bearer "

    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[security.ALGORITHM])
        token_data = TokenPayload(**payload)
    except (InvalidTokenError, ValidationError):
        return None

    user = session.get(User, token_data.sub)
    if not user or not user.is_active:
        return None

    return user
    
# Obtener el usuario actual a partir del token
def get_current_user(session: SessionDep, token: TokenDep) -> User:
    try:
        payload = jwt.decode(
            token, settings.SECRET_KEY, algorithms=[security.ALGORITHM]
        )
        token_data = TokenPayload(**payload)
    except (InvalidTokenError, ValidationError):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Could not validate credentials",
        )

    user = session.get(User, token_data.sub)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if not user.is_active:
        raise HTTPException(status_code=400, detail="Inactive user")
    return user


# Dependencia que devuelve el usuario actual
CurrentUser = Annotated[User, Depends(get_current_user)]


# Superusuario
def get_current_active_superuser(current_user: CurrentUser, db: SessionDep) -> User:
    if not is_admin(current_user, db) and not is_platform_admin(current_user,db):
        logger.info("[DB:] Usuario no es superusuario:%s", current_user.email)
        raise HTTPException(
            status_code=403, detail="El usuario no tiene privilegios suficientes"
        )
    logger.info("[DB:] Usuario es superusuario:%s", current_user.email)
    return current_user

# ✅ Parsear FormData y crear ChatRequest manualmente
def parse_form(message: str = Form(...)) -> ChatRequest:
    return ChatRequest(message=message)


def get_empresa_actual(
    dominio: str = Path(..., description="Dominio en la URL"),
    db: Session = Depends(get_db),
    current_user= Depends(get_current_user_optional)
) -> Empresa:
    """
    Valida que el dominio existe y pertenece a la empresa del usuario autenticado.
    Requiere login previo.
    """
    empresa = crud_empresa.get_by_dominio(db, dominio)
    
    if not empresa:
        raise HTTPException(status_code=404, detail="Empresa no encontrada")
    
    if  current_user is None:
        return empresa  # Si no hay usuario, solo devolvemos la empresa    

    if empresa.id != current_user.empresa_id:
        raise HTTPException(status_code=403, detail="Acceso no autorizado al dominio")

    return empresa

 
