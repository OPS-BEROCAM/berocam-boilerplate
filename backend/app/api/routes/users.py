import uuid
from typing import Any, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import delete, exists, func, or_, select
from sqlalchemy.orm import Session

from app import crud, models
from app.api.deps import (
    CurrentUser,
    SessionDep,
    get_current_active_superuser,
    get_empresa_actual,
    get_db,
)
from app.core.config import settings
from app.core.security import get_password_hash, verify_password, is_admin
from app.core.settings_from_db import SettingsFromDB
from app.models import Item, User
from app.models.cuenta import Cuenta
from app.models.contacto import Contacto
from app.schemas import (
    Message,
    UpdatePassword,
    UserCreate,
    UserPublic,
    UserRegister,
    UsersPublic,
    UserUpdate,
    UserUpdateMe,
    UserLanguageUpdate,
)
from app.schemas.cuenta import CuentaOut as ClienteOut
from app.utils.utils import generate_new_account_email, send_email
from app.crud import get_default_role, create_user as crud_create_user
from app.services.user_purge import purge_user_by_canal_id
from app.utils.logger import logger

Cliente = Cuenta

router = APIRouter(prefix="/users", tags=["users"])

from app.utils.phone import normalize_phone_for_storage, PhoneNumberError

PHONE_FIELD = "telefono_contacto"
DEFAULT_PHONE_REGION = "ES"  # República Dominicana

# (Opcional) lista de idiomas permitidos
SUPPORTED_LANGS = {"es", "en", "fr"}


def _normalize_user_phone_or_422(user_obj):
    """
    Lee user_obj.telefono_contacto, lo normaliza para almacenamiento
    y, si es inválido, lanza HTTPException 422 con loc=["body", "telefono_contacto"].
    """
    raw_phone = getattr(user_obj, PHONE_FIELD, None)

    # Si no viene nada, dejamos None
    if raw_phone is None:
        return

    try:
        normalized = normalize_phone_for_storage(
            raw_phone,
            default_region=DEFAULT_PHONE_REGION,
        )
        setattr(user_obj, PHONE_FIELD, normalized)
    except PhoneNumberError:
        # Formato tipo FastAPI para que el front pueda mapearlo a setError
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=[
                {
                    "loc": ["body", PHONE_FIELD],
                    "msg": "PHONE_INVALID",
                    "type": "value_error.phone",
                }
            ],
        )

# ---------------------------------------------------------------------
# LISTAR USUARIOS (permite operador; filtra según rol)
# ---------------------------------------------------------------------
@router.get("/", response_model=UsersPublic, operation_id="usersReadUsers")
def read_users(
    current_user: CurrentUser,
    session: SessionDep,
    empresa=Depends(get_empresa_actual),
    skip: int = 0,
    limit: int = 100,
    q: Optional[str] = Query(None, description="Filtro por nombre, apellidos, email o teléfono"),
) -> Any:
    """
    Lista usuarios (según rol) con filtro de búsqueda:
      - nombre / apellidos
      - email
      - teléfono de contacto
      - canal_id en usuarios_canal (email/teléfono)
    """

    search = (q or "").strip()
    search_lower = search.lower()
    phone_digits = "".join(ch for ch in search if ch.isdigit())

    def _normalize_phone_expr(expr):
        base = func.lower(func.coalesce(expr, ""))
        base = func.replace(base, "+", "")
        base = func.replace(base, " ", "")
        base = func.replace(base, "-", "")
        base = func.replace(base, "(", "")
        base = func.replace(base, ")", "")
        return base

    def _apply_search(stmt):
        if not search:
            return stmt
        like_term = f"%{search_lower}%"
        search_filters = [
            func.lower(func.coalesce(User.nombre, "")).like(like_term),
            func.lower(func.coalesce(User.apellido_1, "")).like(like_term),
            func.lower(func.coalesce(User.apellido_2, "")).like(like_term),
            func.lower(func.coalesce(User.email, "")).like(like_term),
            func.lower(
                func.concat(
                    func.coalesce(User.nombre, ""),
                    " ",
                    func.coalesce(User.apellido_1, ""),
                    " ",
                    func.coalesce(User.apellido_2, ""),
                )
            ).like(like_term),
        ]
        if phone_digits:
            search_filters.append(_normalize_phone_expr(User.telefono_contacto).like(f"%{phone_digits}%"))

        canal_filters = [func.lower(func.coalesce(models.UsuarioCanal.canal_id, "")).like(like_term)]
        if phone_digits:
            canal_filters.append(_normalize_phone_expr(models.UsuarioCanal.canal_id).like(f"%{phone_digits}%"))

        search_filters.append(
            exists().where(
                models.UsuarioCanal.user_id == User.id,
                models.UsuarioCanal.empresa_id == empresa.id,
                or_(*canal_filters),
            )
        )

        return stmt.where(or_(*search_filters))

    # SUPERUSER: todos los usuarios del sistema
    if getattr(current_user, "is_superuser", False):
        stmt = select(User)

# OPERADOR: usuarios ligados a cuentas de su empresa (contacto -> cuenta)
    elif (current_user.role and (current_user.role.name or "").lower() == "operador"):
        subq = (
            select(Contacto.user_id)
            .join(Cliente, Cliente.id == Contacto.cuenta_id)
            .where(Cliente.empresa_id == empresa.id)
            .distinct()
            .subquery()
        )

        stmt = select(User).where(User.id.in_(select(subq.c.user_id)))

    # RESTO DE ROLES: todos los usuarios de su empresa
    else:
        stmt = select(User).where(User.empresa_id == empresa.id)

    stmt = _apply_search(stmt)

    total = session.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    users = (
        session.execute(
            stmt.order_by(User.id)
            .offset(skip)
            .limit(limit)
        )
        .scalars()
        .all()
    )

    return UsersPublic(
        data=[
            UserPublic(
                id=u.id,
                email=u.email,
                full_name=u.full_name,
                role_name=u.role.name if u.role else None,
                role_id=u.role_id,
                apellido_1=u.apellido_1,
                apellido_2=u.apellido_2,
                nombre=u.nombre,
                telefono_contacto=u.telefono_contacto,
                dominio=empresa.dominio if empresa else None,
                language=u.language, 
                is_active=u.is_active,
            )
            for u in users
        ],
        count=total,
    )


@router.post("/", dependencies=[Depends(get_current_active_superuser)], response_model=UserPublic, operation_id="usersCreateUser")
def create_user(
    *,
    session: SessionDep,
    empresa=Depends(get_empresa_actual),
    user_in: UserCreate,
    send_email: bool = Query(
        default=True,
        description="Si es false, no envía correo de bienvenida. Por defecto envía.",
    ),
) -> Any:
    if user_in.email:
        user = crud.get_user_by_email(session=session, email=user_in.email, empresa_id=empresa.id)
        if user:
            raise HTTPException(status_code=400, detail="Ya existe un usuario con este correo electrónico en el sistema.")

    # Fuerza rol cliente siempre
    try:
        user_in.role_id = SettingsFromDB.get_role_id_by_slug(session, "cliente")
    except Exception as e:
        logger.warning("No se pudo asignar rol cliente al crear usuario: %s", e)
    
    _normalize_user_phone_or_422(user_in)
    db_obj = crud_create_user(session=session,user_create=user_in,empresa_id=empresa.id)
    #session.add(db_obj)
    session.commit()
    session.refresh(db_obj)
    if send_email and settings.emails_enabled and user_in.email:
        email_data = generate_new_account_email(
            email_to=user_in.email, username=user_in.email, password=user_in.password,
            dominio=empresa.dominio if empresa else "berocam",
        )
        send_email(
            email_to=user_in.email,
            subject=email_data.subject,
            html_content=email_data.html_content,
            db=session,
            empresa_id=empresa.id if empresa else None,
        )
    return db_obj


@router.patch("/me", response_model=UserPublic, operation_id="usersUpdateUserMe")
def update_user_me(
    *,
    session: SessionDep,
    user_in: UserUpdateMe,
    current_user: CurrentUser,
) -> Any:
    if user_in.email:
        existing_user = crud.get_user_by_email(session=session, email=user_in.email, empresa_id=current_user.empresa_id)
        if existing_user and existing_user.id != current_user.id:
            raise HTTPException(status_code=409, detail="Ya existe un usuario con este correo")
    _normalize_user_phone_or_422(user_in)
    user_data = user_in.model_dump(exclude_unset=True)
    for key, value in user_data.items():
        setattr(current_user, key, value)
    session.add(current_user)
    session.commit()
    session.refresh(current_user)
    return current_user


@router.patch("/me/password", response_model=Message, operation_id="usersUpdatePasswordMe")
def update_password_me(
    *,
    session: SessionDep,
    body: UpdatePassword,
    current_user: CurrentUser,
) -> Any:
    if not verify_password(body.current_password, current_user.hashed_password):
        raise HTTPException(status_code=400, detail="Incorrect password")
    if body.current_password == body.new_password:
        raise HTTPException(status_code=400, detail="New password cannot be the same as the current one")
    current_user.hashed_password = get_password_hash(body.new_password)
    session.add(current_user)
    session.commit()
    return Message(message="Password updated successfully")


@router.patch("/me/language", response_model=UserPublic, operation_id="usersUpdateLanguageMe")
def update_language_me(
    *,
    session: SessionDep,
    body: UserLanguageUpdate,
    current_user: CurrentUser,
) -> Any:
    # (Opcional) validación contra SUPPORTED_LANGS
    if body.language not in SUPPORTED_LANGS:
        raise HTTPException(status_code=400, detail="Idioma no soportado")

    current_user.language = body.language
    session.add(current_user)
    session.commit()
    session.refresh(current_user)
    return current_user


@router.get("/me", response_model=UserPublic, operation_id="usersReadUserMe")
def read_user_me(
    *,
    session: SessionDep,
    current_user: CurrentUser,
) -> Any:
    session.refresh(current_user, attribute_names=["role"])
    return UserPublic(
        id=current_user.id,
        email=current_user.email,
        full_name=current_user.full_name,
        nombre=current_user.nombre,
        apellido_1=current_user.apellido_1,
        apellido_2=current_user.apellido_2,
        telefono_contacto=current_user.telefono_contacto,
        role_name=current_user.role.name if current_user.role else None,
        dominio=current_user.empresa.dominio if current_user.empresa else None,
        language=current_user.language,  
        is_active=current_user.is_active,
        role_id=current_user.role_id,
    )


@router.delete("/me", response_model=Message, operation_id="usersDeleteUserMe")
def delete_user_me(
    session: SessionDep,
    current_user: CurrentUser,
) -> Message:
    if is_admin(current_user, session):
        raise HTTPException(status_code=403, detail="Super users are not allowed to delete themselves")
    session.delete(current_user)
    session.commit()
    return Message(message="User deleted successfully")


@router.post("/signup", response_model=UserPublic, operation_id="usersRegisterUser")
def register_user(
    user_in: UserRegister,
    session: SessionDep,
    empresa=Depends(get_empresa_actual),
) -> Any:
    if user_in.email:
        user = crud.get_user_by_email(session=session, email=user_in.email, empresa_id=empresa.id)
        if user:
            raise HTTPException(status_code=400, detail="Ya existe un usuario con este correo electrónico en el sistema.")
     
    try:
        user_in.role_id = SettingsFromDB.get_role_id_by_slug(session, "cliente")
    except Exception as e:
        logger.warning("No se pudo asignar rol cliente al registrar usuario: %s", e)
    _normalize_user_phone_or_422(user_in)
    db_obj= crud_create_user(session = session, user_create=user_in, empresa_id=empresa.id)
    #session.add(db_obj)
    session.commit()
    session.refresh(db_obj)

    if settings.emails_enabled and user_in.email:
        email_data = generate_new_account_email(
            email_to=user_in.email, username=user_in.email, password=user_in.password,
            dominio=empresa.dominio if empresa else "berocam",
        )
        send_email(
            email_to=user_in.email,
            subject=email_data.subject,
            html_content=email_data.html_content,
            db=session,
            empresa_id=empresa.id if empresa else None,
        )
    return db_obj


@router.get("/{user_id}", response_model=UserPublic, operation_id="usersReadUserById")
def read_user_by_id(
    user_id: uuid.UUID,
    session: SessionDep,
    current_user: CurrentUser,
    empresa=Depends(get_empresa_actual),
) -> Any:
    user = session.get(User, user_id)
    if not user or user.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="User not found")
    if user == current_user:
        return user
    if not is_admin(current_user):
        raise HTTPException(status_code=403, detail="Sin privilegios suficientes")
    user.dominio = empresa.dominio if empresa else None
    return user


@router.patch(
    "/{user_id}",
    dependencies=[Depends(get_current_active_superuser)],
    response_model=UserPublic,
    operation_id="usersUpdateUser",
)
def update_user(
    *,
    session: SessionDep,
    empresa = Depends(get_empresa_actual),
    user_id: uuid.UUID,
    user_in: UserUpdate,
) -> Any:
    db_user = session.get(User, user_id)
    if not db_user or db_user.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="El usuario no existe o no pertenece a la empresa actual")

    if user_in.email:
        existing_user = crud.get_user_by_email(session=session, email=user_in.email, empresa_id=empresa.id)
        if existing_user and existing_user.id != user_id:
            raise HTTPException(status_code=409, detail="Ya existe un usuario con este email")

    # 👇 usa el CRUD que ya maneja el hash si viene "password"
    _normalize_user_phone_or_422(user_in)
    db_user = crud.update_user(session=session, db_user=db_user, user_in=user_in)
    return db_user


@router.delete(
    "/purge/by-canal/{canal_id}",
    dependencies=[Depends(get_current_active_superuser)],
    response_model=Message,
    operation_id="usersPurgeByCanalId",
)
def purge_user_and_related_by_canal_id(
    canal_id: str,
    session: SessionDep,
    empresa=Depends(get_empresa_actual),
) -> Message:
    """
    Elimina un usuario y todos sus datos asociados resolviéndolo por canal_id
    (primero UsuarioCanal en la empresa; si no existe, por email).
    Orden: direcciones -> cuentas -> usuario_canal -> usuario.
    """
    try:
        user = purge_user_by_canal_id(session, empresa.id, canal_id)
        return Message(message=f"Usuario {user.id} y datos asociados eliminados")
    except HTTPException as e:
        if e.status_code == status.HTTP_404_NOT_FOUND:
            # No es error operativo: simplemente no hay usuario para ese canal_id
            logger.info(
                "[PURGE_USER_ROUTE] No user found canal_id=%s empresa_id=%s",
                canal_id,
                empresa.id,
            )
            return Message(message="No se encontró usuario para ese canal_id")
        # Otros HTTPException: registramos y propagamos
        logger.exception(
            "[PURGE_USER_ROUTE] HTTPException canal_id=%s empresa_id=%s", canal_id, empresa.id
        )
        raise
    except Exception:
        logger.exception(
            "[PURGE_USER_ROUTE] Error inesperado canal_id=%s empresa_id=%s", canal_id, empresa.id
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error inesperado al purgar usuario",
        )


@router.delete("/{user_id}", dependencies=[Depends(get_current_active_superuser)], response_model=Message, operation_id="usersDeleteUser")
def delete_user(
    session: SessionDep,
    current_user: CurrentUser,
    user_id: uuid.UUID,
    empresa=Depends(get_empresa_actual),
) -> Message:
    user = session.get(User, user_id)
    if not user or user.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="User not found")
    if user == current_user:
        raise HTTPException(status_code=403, detail="Los Super usuarios no pueden eliminarse a sí mismos")
    session.execute(delete(Item).where(Item.owner_id == user_id))
    session.delete(user)
    session.commit()
    return Message(message="EL usuario ha sido eliminado correctamente")


@router.get("/{user_id}/cuentas", response_model=List[ClienteOut])
def get_cuentas_por_usuario(
    user_id: uuid.UUID,
    db: Session = Depends(get_db),
    empresa=Depends(get_empresa_actual),
):
    # Cuentas del usuario, restringidas a la empresa actual
    contactos = (
        db.query(Contacto)
        .join(Cliente, Cliente.id == Contacto.cuenta_id)
        .filter(Contacto.user_id == user_id, Cliente.empresa_id == empresa.id)
        .all()
    )
    cuenta_ids = list({c.cuenta_id for c in contactos})
    if not cuenta_ids:
        return []
    cuentas = db.query(Cliente).filter(Cliente.id.in_(cuenta_ids)).all()
    return cuentas
