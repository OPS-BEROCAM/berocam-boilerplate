from fastapi.encoders import jsonable_encoder
from sqlmodel import Session

from app import crud
from app.crud.empresa import crud_empresa
from app.core.security import verify_password
from app.models import User
from app.schemas.user import UserCreate, UserUpdate
from app.schemas.empresa import EmpresaCreate
from app.tests.utils.utils import random_email, random_lower_string


def test_create_user(db: Session, create_empresa) -> None:
    empresa = create_empresa()
    email = random_email()
    password = random_lower_string()
    user_in = UserCreate(email=email, password=password)
    user = crud.create_user(session=db, user_create=user_in, empresa_id=empresa.id)
    assert user.email == email
    assert hasattr(user, "hashed_password")


def test_authenticate_user(db: Session, create_empresa) -> None:
    empresa = create_empresa()
    email = random_email()
    password = random_lower_string()
    user_in = UserCreate(email=email, password=password)
    user = crud.create_user(session=db, user_create=user_in, empresa_id=empresa.id)
    authenticated_user = crud.authenticate(session=db, email=email, password=password, empresa_id=empresa.id)
    assert authenticated_user
    assert user.email == authenticated_user.email


def test_not_authenticate_user(db: Session, create_empresa) -> None:
    empresa = create_empresa()
    email = random_email()
    password = random_lower_string()
    user = crud.authenticate(session=db, email=email, password=password, empresa_id=empresa.id)
    assert user is None


def test_check_if_user_is_active(db: Session, create_empresa) -> None:
    empresa = create_empresa()
    email = random_email()
    password = random_lower_string()
    user_in = UserCreate(email=email, password=password)
    user = crud.create_user(session=db, user_create=user_in, empresa_id=empresa.id)
    assert user.is_active is True


def test_check_if_user_is_active_inactive(db: Session, create_empresa) -> None:
    empresa = create_empresa()
    email = random_email()
    password = random_lower_string()
    user_in = UserCreate(email=email, password=password, disabled=True)
    user = crud.create_user(session=db, user_create=user_in, empresa_id=empresa.id)
    assert user.is_active


# def test_check_if_user_is_superuser(db: Session, create_empresa) -> None:
#     empresa = create_empresa()
#     email = random_email()
#     password = random_lower_string()
#     user_in = UserCreate(email=email, password=password, is_superuser=True)
#     user = crud.create_user(session=db, user_create=user_in, empresa_id=empresa.id)
#     assert user.is_superuser is True


# def test_check_if_user_is_superuser_normal_user(db: Session, create_empresa) -> None:
#     empresa = create_empresa()
#     username = random_email()
#     password = random_lower_string()
#     user_in = UserCreate(email=username, password=password)
#     user = crud.create_user(session=db, user_create=user_in, empresa_id=empresa.id)
#     assert user.is_superuser is False


def test_get_user(db: Session, create_empresa) -> None:
    empresa = create_empresa()
    password = random_lower_string()
    username = random_email()
    user_in = UserCreate(email=username, password=password, is_superuser=True)
    user = crud.create_user(session=db, user_create=user_in, empresa_id=empresa.id)
    user_2 = db.get(User, user.id)
    assert user_2
    assert user.email == user_2.email
    assert jsonable_encoder(user) == jsonable_encoder(user_2)


def test_update_user(db: Session, create_empresa) -> None:
    empresa = create_empresa()
    password = random_lower_string()
    email = random_email()
    user_in = UserCreate(email=email, password=password, is_superuser=True)
    user = crud.create_user(session=db, user_create=user_in, empresa_id=empresa.id)
    new_password = random_lower_string()
    user_in_update = UserUpdate(password=new_password, is_superuser=True)
    if user.id is not None:
        crud.update_user(session=db, db_user=user, user_in=user_in_update)
    user_2 = db.get(User, user.id)
    assert user_2
    assert user.email == user_2.email
    assert verify_password(new_password, user_2.hashed_password)
