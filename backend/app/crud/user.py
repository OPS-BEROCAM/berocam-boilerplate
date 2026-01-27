import uuid
from typing import Optional, Any
from sqlalchemy.orm import Session
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.security import get_password_hash, verify_password
from app.models import User
from app.schemas import UserCreate, UserUpdate
from app.schemas.cuenta import CuentaCreate
from app.schemas.contacto import ContactoCreate
from app.crud.cuenta import crud_cuenta
from app.crud.contacto import  crud_contacto
from app.models.contacto import Contacto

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
        language=getattr(user_create, "language", None) or "es",
    )

    session.add(db_user)
    session.flush()
    
    # Añadimos la cuenta de facturación asociada
    cuenta_in = CuentaCreate(
                    tipo_cuenta="persona",          # según tu enumeración
                    nombre=db_user.nombre or "",
                    apellido_1=db_user.apellido_1 or None,
                    apellido_2=db_user.apellido_2 or None,
                    email=db_user.email or None,
                    telefono=db_user.telefono_contacto or None,
                    numero_documento=None,         # si tu modelo lo permite nulo
                    nacionalidad = None,
                    factura_oficial = False,
                    is_principal= True,


                )
    cuenta = crud_cuenta.create(session, cuenta_in, empresa_id)
    contacto_in = ContactoCreate(
                    cuenta_id=cuenta.id,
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

    # Sincroniza datos de contacto básicos con la cuenta principal y su contacto asociado
    principal_cuenta = None
    if db_user.empresa_id:
        principal_cuenta = crud_cuenta.get_principal_by_user_id(
            session, user_id=db_user.id, empresa_id=db_user.empresa_id
        )

    if principal_cuenta:
        def _fill_if_empty(obj, attr, new_val):
            if new_val is None:
                return False
            current = getattr(obj, attr, None)
            if current:
                return False
            setattr(obj, attr, new_val)
            return True

        # Rellena campos vacíos de la cuenta principal
        _fill_if_empty(principal_cuenta, "nombre", db_user.nombre)
        _fill_if_empty(principal_cuenta, "apellido_1", db_user.apellido_1)
        _fill_if_empty(principal_cuenta, "apellido_2", db_user.apellido_2)
        _fill_if_empty(principal_cuenta, "email", db_user.email)
        _fill_if_empty(principal_cuenta, "telefono", db_user.telefono_contacto)

        # Rellena campos vacíos del contacto principal vinculado a la cuenta
        contacto_principal = (
            session.query(Contacto)
            .filter(
                Contacto.user_id == db_user.id,
                Contacto.cuenta_id == principal_cuenta.id,
            )
            .order_by(Contacto.principal.desc())
            .first()
        )
        if contacto_principal:
            _fill_if_empty(contacto_principal, "email", db_user.email)
            _fill_if_empty(contacto_principal, "telefono", db_user.telefono_contacto)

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
    if not email:
        return None
    stmt = select(User).where(User.email == email,User.empresa_id == empresa_id)
    result = session.execute(stmt).scalars().first()
    return result

 
def authenticate(*, session: Session, email: str, password: str, empresa_id : uuid.UUID) -> Optional[User]:
    user = get_user_by_email(session=session, email=email,empresa_id=empresa_id)
    if not user or not verify_password(password, user.hashed_password):
        return None
    return user
