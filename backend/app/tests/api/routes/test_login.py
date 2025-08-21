import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from app.tests.utils.utils import random_email, random_lower_string
from app.schemas.user import UserCreate
from app.crud import create_user
from app.schemas.empresa import EmpresaCreate
from app.crud.empresa import crud_empresa


@pytest.fixture
def create_empresa(db: Session):
    def _create():
        empresa_in = EmpresaCreate(
            nombre="Empresa Login Test",
            dominio=f"login-test-{random_lower_string()}",
            email_contacto="test@login.com",
        )
        return crud_empresa.create(db, empresa_in)
    return _create


def test_login_access_token(client: TestClient, db: Session, create_empresa):
    username = random_email()
    password = random_lower_string()
    empresa = create_empresa()
    dominio = empresa.dominio

    user_in = UserCreate(email=username, password=password)
    user = create_user(session=db, user_create=user_in, empresa_id=empresa.id)

    login_data = {"username": username, "password": password}
    response = client.post(
        f"{settings.API_V1_STR}/{dominio}/login/access-token", data=login_data
    )

    assert response.status_code == 200, response.text
    tokens = response.json()
    assert "access_token" in tokens
    assert tokens["token_type"] == "bearer"


def test_login_wrong_credentials(client: TestClient, create_empresa):
    empresa = create_empresa()
    dominio = empresa.dominio
    login_data = {"username": "wrong@example.com", "password": "badpass"}

    response = client.post(
        f"{settings.API_V1_STR}/{dominio}/login/access-token", data=login_data
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Email o contraseña incorrectos"
