from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app import crud
from app.core.config import settings
from app.models import User
from app.schemas import UserCreate, UserUpdate
from app.tests.utils.utils import random_email, random_lower_string


def user_authentication_headers(
    *, client: TestClient, email: str, password: str, dominio:str
) -> dict[str, str]:
    """
    Devuelve cabeceras de autenticación para un usuario con email y contraseña dados.
    """
    data = {"username": email, "password": password}
    r = client.post(f"{settings.API_V1_STR}/{dominio}/login/access-token", data=data)
    response = r.json()
    if "access_token" not in response:
        raise ValueError(f"Login fallido: {response}")

    auth_token = response["access_token"]
    headers = {"Authorization": f"Bearer {auth_token}"}
    return headers


def create_random_user(db: Session) -> User:
    """
    Crea un usuario con email y contraseña aleatorios en la base de datos.
    """
    email = random_email()
    password = random_lower_string()
    user_in = UserCreate(email=email, password=password)
    user = crud.create_user(session=db, user_create=user_in, empresa_id=None)  # Assuming empresa_id is not required here
    return user


def authentication_token_from_email(
    *, client: TestClient, email: str, password: str, dominio: str
) -> dict[str, str]:
    """
    Devuelve un token JWT válido para un usuario ya existente.
    """
    data = {"username": email, "password": password}
    response = client.post(f"/api/v1/{dominio}/login/access-token", data=data)

    if response.status_code != 200:
        raise ValueError(f"Login fallido: {response.json()}")

    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}