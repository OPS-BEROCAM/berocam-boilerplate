from uuid import UUID, uuid4
from datetime import time

from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.models import Empresa
from app.core.config import settings


def test_crear_zona_geografica(
    client: TestClient,
    db: Session,
    create_empresa,
    admin_token_headers,
):
    headers, dominio = admin_token_headers
    empresa = db.exec(select(Empresa).where(Empresa.dominio == dominio)).first()
    assert empresa

    data = {
        "nombre": "Zona Norte",
        "jornada_inicio": "08:00",
        "jornada_fin": "17:00",
    }

    response = client.post(
        f"{settings.API_V1_STR}/{dominio}/zonas-geograficas/",
        headers=headers,
        json=data,
    )

    assert response.status_code == 200
    content = response.json()
    assert content["nombre"] == data["nombre"]
    assert content["jornada_inicio"].startswith(data["jornada_inicio"])
    assert content["jornada_fin"].startswith(data["jornada_fin"])
    assert UUID(content["id"])


def test_listar_zonas_geograficas(
    client: TestClient,
    db: Session,
    create_zona,
    admin_token_headers,
):
    headers, dominio = admin_token_headers
    empresa = db.exec(select(Empresa).where(Empresa.dominio == dominio)).first()
    assert empresa is not None

    zona = create_zona(empresa_id=empresa.id)

    response = client.get(
        f"{settings.API_V1_STR}/{dominio}/zonas-geograficas/",
        headers=headers,
    )

    assert response.status_code == 200
    content = response.json()
    assert isinstance(content, list)
    assert any(z["id"] == str(zona.id) for z in content)


def test_obtener_zona_geografica(
    client: TestClient,
    db: Session,
    create_zona,
    admin_token_headers,
):
    headers, dominio = admin_token_headers
    empresa = db.exec(select(Empresa).where(Empresa.dominio == dominio)).first()
    assert empresa is not None

    zona = create_zona(empresa_id=empresa.id)

    response = client.get(
        f"{settings.API_V1_STR}/{dominio}/zonas-geograficas/{zona.id}",
        headers=headers,
    )

    assert response.status_code == 200
    content = response.json()
    assert content["id"] == str(zona.id)
    assert content["nombre"] == zona.nombre


def test_actualizar_zona_geografica(
    client: TestClient,
    db: Session,
    create_zona,
    admin_token_headers,
):
    headers, dominio = admin_token_headers
    empresa = db.exec(select(Empresa).where(Empresa.dominio == dominio)).first()
    assert empresa is not None

    zona = create_zona(empresa_id=empresa.id)

    update_data = {
        "nombre": "Zona Centro",
        "jornada_inicio": "09:00",
        "jornada_fin": "18:00",
    }

    response = client.put(
        f"{settings.API_V1_STR}/{dominio}/zonas-geograficas/{zona.id}",
        headers=headers,
        json=update_data,
    )

    assert response.status_code == 200
    content = response.json()
    assert content["nombre"] == update_data["nombre"]
    assert content["jornada_inicio"].startswith(update_data["jornada_inicio"])
    assert content["jornada_fin"].startswith(update_data["jornada_fin"])


def test_eliminar_zona_geografica(
    client: TestClient,
    db: Session,
    create_zona,
    admin_token_headers,
):
    headers, dominio = admin_token_headers
    empresa = db.exec(select(Empresa).where(Empresa.dominio == dominio)).first()
    assert empresa is not None

    zona = create_zona(empresa_id=empresa.id)
    response = client.delete(
        f"{settings.API_V1_STR}/{dominio}/zonas-geograficas/{zona.id}",
        headers=headers,
    )

    assert response.status_code == 200
    content = response.json()
    assert content["detail"] == "Zona geográfica eliminada"

    # Confirmar que fue eliminada
    get_response = client.get(
        f"{settings.API_V1_STR}/{dominio}/zonas-geograficas/{zona.id}",
        headers=headers,
    )
    assert get_response.status_code == 404


def test_obtener_zona_geografica_not_found(
    client: TestClient,
    admin_token_headers,
):
    headers, dominio = admin_token_headers

    response = client.get(
        f"{settings.API_V1_STR}/{dominio}/zonas-geograficas/{uuid4()}",
        headers=headers,
    )

    assert response.status_code == 404
    content = response.json()
    assert content["detail"] == "Zona no encontrada"
