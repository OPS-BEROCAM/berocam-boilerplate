from datetime import date
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.core.config import settings
from app.models.empresa import Empresa
from app.schemas.recurso import RecursoUpdate


def test_crear_recurso(
    client: TestClient,
    db: Session,
    create_empresa,
    create_zona,
    admin_token_headers,
):
    headers, dominio = admin_token_headers
    empresa = db.exec(select(Empresa).where(Empresa.dominio == dominio)).first()
    assert empresa

    zona = create_zona(empresa_id=empresa.id)

    data = {
        "nombre": "Recurso Test",
        "tipo_recurso": "tecnico",
        "zona_id": str(zona.id),
        "periodo_inicio": "2025-01-01",
        "periodo_fin": "2025-12-31",
    }

    response = client.post(
        f"{settings.API_V1_STR}/{dominio}/recursos/",
        headers=headers,
        json=data,
    )

    assert response.status_code == 200
    content = response.json()
    assert content["nombre"] == data["nombre"]
    assert content["tipo_recurso"] == data["tipo_recurso"]
    assert content["zona_id"] == str(zona.id)


def test_listar_recursos(
    client: TestClient,
    create_recurso,
    admin_token_headers,
):
    headers, dominio = admin_token_headers
    create_recurso()

    response = client.get(
        f"{settings.API_V1_STR}/{dominio}/recursos/",
        headers=headers,
    )
    assert response.status_code == 200
    content = response.json()
    assert isinstance(content, list)
    assert len(content) >= 1


def test_obtener_recurso(
    client: TestClient,
    create_recurso,
    admin_token_headers,
    db: Session,
):
    headers, dominio = admin_token_headers
    empresa = db.exec(select(Empresa).where(Empresa.dominio == dominio)).first()
    recurso = create_recurso(empresa_id=empresa.id)

    response = client.get(
        f"{settings.API_V1_STR}/{dominio}/recursos/{recurso.id}",
        headers=headers,
    )
    assert response.status_code == 200
    content = response.json()
    assert UUID(content["id"]) == recurso.id


def test_actualizar_recurso(
    client: TestClient,
    create_recurso,
    admin_token_headers,
    db: Session,
):
    headers, dominio = admin_token_headers
    empresa = db.exec(select(Empresa).where(Empresa.dominio == dominio)).first()
    recurso = create_recurso(empresa_id=empresa.id)

    update_data = {
        "nombre": "Recurso Actualizado",
        "tipo_recurso": recurso.tipo_recurso,
        "zona_id": str(recurso.zona_id),
        "periodo_inicio": "2025-02-01",
        "periodo_fin": "2025-12-15",
    }

    response = client.put(
        f"{settings.API_V1_STR}/{dominio}/recursos/{recurso.id}",
        headers=headers,
        json=update_data,
    )

    assert response.status_code == 200
    content = response.json()
    assert content["nombre"] == update_data["nombre"]
    assert content["periodo_inicio"] == update_data["periodo_inicio"]


def test_eliminar_recurso(
    client: TestClient,
    create_recurso,
    admin_token_headers,
    db: Session,
):
    headers, dominio = admin_token_headers
    empresa = db.exec(select(Empresa).where(Empresa.dominio == dominio)).first()
    recurso = create_recurso(empresa_id=empresa.id)

    response = client.delete(
        f"{settings.API_V1_STR}/{dominio}/recursos/{recurso.id}",
        headers=headers,
    )

    assert response.status_code == 200
    content = response.json()
    assert content["detail"] == "Recurso eliminado"


def test_obtener_recurso_not_found(
    client: TestClient,
    admin_token_headers,
):
    headers, dominio = admin_token_headers
    response = client.get(
        f"{settings.API_V1_STR}/{dominio}/recursos/{uuid4()}",
        headers=headers,
    )
    assert response.status_code == 404
    content = response.json()
    assert content["detail"] == "Recurso no encontrado"
