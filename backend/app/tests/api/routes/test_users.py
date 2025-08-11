import uuid
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app import crud
from app.core.security import verify_password
from app.models.user import User
from app.schemas.user import UserCreate
from app.tests.utils.utils import random_email, random_lower_string


def login_user(client: TestClient, email: str, password: str, dominio: str):
    login_data = {"username": email, "password": password}
    response = client.post(f"/api/v1/{dominio}/login/access-token", data=login_data)
    assert response.status_code == 200
    return response.json()["access_token"]


def test_create_user(client: TestClient, db: Session, create_empresa):
    empresa = create_empresa()
    dominio = empresa.dominio
    email = random_email()
    password = "password123"
    
    user_in = UserCreate(email=email, password=password, nombre="Pollo", apellido_1="Perez", apellido_2="Gomez")
    user = crud.user.create_user(session=db, user_create=user_in, empresa_id=empresa.id)

    assert user.email == email
    assert verify_password(password, user.hashed_password)
    assert user.nombre == "Pollo"
    assert user.apellido_1 == "Perez"
    assert user.apellido_2 == "Gomez"


def test_get_user_me(client: TestClient, db: Session, create_empresa):
    empresa = create_empresa()
    dominio = empresa.dominio
    email = random_email()
    password = "pass1234"
    user_in = UserCreate(email=email, password=password)
    crud.user.create_user(session=db, user_create=user_in, empresa_id=empresa.id)

    token = login_user(client, email, password, dominio)
    headers = {"Authorization": f"Bearer {token}"}

    response = client.get(f"/api/v1/{dominio}/users/me", headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert data["email"] == email


def test_get_user_by_id(client: TestClient, db: Session, create_empresa):
    empresa = create_empresa()
    dominio = empresa.dominio
    email = random_email()
    password = "pass1234"
    user_in = UserCreate(email=email, password=password)
    user = crud.user.create_user(session=db, user_create=user_in, empresa_id=empresa.id)

    token = login_user(client, email, password, dominio)
    headers = {"Authorization": f"Bearer {token}"}

    response = client.get(f"/api/v1/{dominio}/users/{user.id}", headers=headers)
    assert response.status_code == 200
    assert response.json()["email"] == email


def test_update_user_me(client: TestClient, db: Session, create_empresa):
    empresa = create_empresa()
    dominio = empresa.dominio
    email = random_email()
    password = "pass1234"
    user = crud.user.create_user(session=db, user_create=UserCreate(email=email, password=password), empresa_id=empresa.id)

    token = login_user(client, email, password, dominio)
    headers = {"Authorization": f"Bearer {token}"}

    new_name = "Nuevo Nombre"
    new_email = random_email()
    
    response = client.patch(
        f"/api/v1/{dominio}/users/me",
        headers=headers,
        json={"email": new_email, "nombre": new_name}
    )

    assert response.status_code == 200
    data = response.json()
    assert data["email"] == new_email
    assert data["nombre"] == new_name


def test_update_user_me_email_exists(client: TestClient, db: Session, create_empresa):
    empresa = create_empresa()
    dominio = empresa.dominio

    user1 = crud.user.create_user(session=db, user_create=UserCreate(email=random_email(), password="12345678"), empresa_id=empresa.id)
    user2_email = random_email()
    user2_password = "12345678"
    crud.user.create_user(session=db, user_create=UserCreate(email=user2_email, password=user2_password), empresa_id=empresa.id)

    token = login_user(client, user1.email, "12345678", dominio)
    headers = {"Authorization": f"Bearer {token}"}

    response = client.patch(
        f"/api/v1/{dominio}/users/me",
        headers=headers,
        json={"email": user2_email}
    )
    assert response.status_code == 409
    assert response.json()["detail"] == "Ya existe un usuario con este correo"


def test_delete_user_me(client: TestClient, db: Session, create_empresa):
    empresa = create_empresa()
    dominio = empresa.dominio

    email = random_email()
    password = "12345678"
    user = crud.user.create_user(session=db, user_create=UserCreate(email=email, password=password), empresa_id=empresa.id)

    token = login_user(client, email, password, dominio)
    headers = {"Authorization": f"Bearer {token}"}

    response = client.delete(f"/api/v1/{dominio}/users/me", headers=headers)
    assert response.status_code == 200
    assert response.json()["message"] == "User deleted successfully"

    assert db.exec(select(user.__class__).where(user.__class__.id == user.id)).first() is None