import uuid
from typing import Optional, Any
from sqlalchemy.orm import Session
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.security import get_password_hash, verify_password
from app.models import User
from app.schemas import UserCreate, UserUpdate
from app.schemas import ClienteConContactoCreate
from app.schemas.cliente import ClienteCreate
from app.schemas.contacto import ContactoCreate
from app.crud.cliente import crud_cliente
from app.crud.contacto import  crud_contacto

def create_user(*, session: Session, user_create: UserCreate,empresa_id: uuid.UUID) -> User:
    
    
    db_user = User(
        email=user_create.email,
        hashed_password=(get_password_hash(user_create.password)),
        is_active=True,
        empresa_id=empresa_id,
        nombre=user_create.nombre,          
        apellido_1=user_create.apellido_1,
        apellido_2=user_create.apellido_2,
        telefono_contacto=user_create.telefono_contacto,
        role_id=user_create.role_id,

        # añade otros campos según tu modelo
    )

    session.add(db_user)
    session.flush()
    
    #Añadimos la cuenta de facturación asociada

    cliente_in = ClienteCreate(
                    tipo_cliente="persona",          # según tu enumeración
                    nombre=db_user.nombre or "",
                    apellido_1=db_user.apellido_1 or None,
                    apellido_2=db_user.apellido_2 or None,
                    email_contacto=db_user.email or None,
                    numero_documento=str(db_user.id),         # si tu modelo lo permite nulo
                    nacionalidad = None,
                    is_principal= True,

                    # estado="incompleto",           # si tienes este campo
                    # origen="auto_user_signup",     # si tienes este campo
                )
    cliente = crud_cliente.create(session, cliente_in, empresa_id)
    contacto_in = ContactoCreate(
                    cliente_id=cliente.id,
                    user_id=db_user.id,
                    principal=True,
                    nacionalidad = None,
                     
                     # Puedes copiar metadatos del usuario si tu esquema los tiene
                    # nombre=db_user.nombre,
                    # apellido_1=db_user.apellido_1,
                    # email=db_user.email,
                )
    crud_contacto.create_contacto(session, contacto_in)

    session.refresh(db_user)
    return db_user
 

def update_user(*, session: Session, db_user: User, user_in: UserUpdate) -> User:
    data = user_in.model_dump(exclude_unset=True)
    if "password" in data:
        data["hashed_password"] = get_password_hash(data.pop("password"))
    for field, value in data.items():
        setattr(db_user, field, value)
    session.commit()
    session.refresh(db_user)
    return db_user

def has_valid_contact(session: Session, user_id: uuid.UUID) -> bool:    
    """
    Comprueba si el usuario tiene datos de contacto válidos.
    Implementa tu lógica real aquí
    """    
    user = session.get(User, user_id)
    if not user:
        return False
    return bool(user.nombre and user.apellido_1  )

def get_user_by_id(session: Session, user_id: uuid.UUID) -> bool:    
    """
    Comprueba si el usuario tiene datos de contacto válidos.
    Implementa tu lógica real aquí
    """    
    user = session.get(User, user_id)
    if not user:
        return None
    return user

def get_user_by_email(*, session: Session, email: str, empresa_id: uuid.UUID) -> Optional[User]:
    stmt = select(User).where(User.email == email,User.empresa_id == empresa_id)
    result = session.execute(stmt).scalars().first()
    return result

 
def authenticate(*, session: Session, email: str, password: str, empresa_id : uuid.UUID) -> Optional[User]:
    user = get_user_by_email(session=session, email=email,empresa_id=empresa_id)
    if not user or not verify_password(password, user.hashed_password):
        return None
    return user

