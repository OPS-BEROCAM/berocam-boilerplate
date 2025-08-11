from uuid import UUID, uuid4
from fastapi.testclient import TestClient
from sqlmodel import Session, select
from app.core.config import settings
from app.models import Empresa
from app.schemas.tipo_servicio_recurso import TipoServicioRecursoUpdate

def test_listar_tipo_servicio_recurso(
    client: TestClient,
    create_tipo_servicio_recurso,
    admin_token_headers,
    db: Session,
):
    headers, dominio = admin_token_headers
    empresa = db.exec(select(Empresa).where(Empresa.dominio == dominio)).first()
    assert empresa

    # Crea el requerimiento en la MISMA empresa del token
    req = create_tipo_servicio_recurso(empresa_id=empresa.id)

    resp = client.get(
        f"{settings.API_V1_STR}/{dominio}/tipos-servicio-recursos/?tipo_servicio_id={req.tipo_servicio_id}",
        headers=headers,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert any(UUID(r["id"]) == req.id for r in data)


def test_obtener_tipo_servicio_recurso(
    client: TestClient,
    create_tipo_servicio_recurso,
    admin_token_headers,
    db: Session,
):
    headers, dominio = admin_token_headers
    empresa = db.exec(select(Empresa).where(Empresa.dominio == dominio)).first()
    assert empresa

    req = create_tipo_servicio_recurso(empresa_id=empresa.id)

    resp = client.get(
        f"{settings.API_V1_STR}/{dominio}/tipos-servicio-recursos/{req.id}",
        headers=headers,
    )
    assert resp.status_code == 200
    body = resp.json()
    assert UUID(body["id"]) == req.id


def test_actualizar_tipo_servicio_recurso(
    client: TestClient,
    create_tipo_servicio_recurso,
    admin_token_headers,
    db: Session,
):
    headers, dominio = admin_token_headers
    empresa = db.exec(select(Empresa).where(Empresa.dominio == dominio)).first()
    assert empresa

    req = create_tipo_servicio_recurso(empresa_id=empresa.id)

    update_json = {
        "tipo_servicio_id": str(req.tipo_servicio_id),  # mantener el mismo servicio
        "tipo_recurso": req.tipo_recurso,
        "cantidad": 2,
        "duracion": 90,
        "buffer": 5,
    }

    resp = client.put(
        f"{settings.API_V1_STR}/{dominio}/tipos-servicio-recursos/{req.id}",
        headers=headers,
        json=update_json,
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["cantidad"] == 2
    assert body["duracion"] == 90
    assert body["buffer"] == 5


def test_eliminar_tipo_servicio_recurso(
    client: TestClient,
    create_tipo_servicio_recurso,
    admin_token_headers,
    db: Session,
):
    headers, dominio = admin_token_headers
    empresa = db.exec(select(Empresa).where(Empresa.dominio == dominio)).first()
    assert empresa

    req = create_tipo_servicio_recurso(empresa_id=empresa.id)

    resp = client.delete(
        f"{settings.API_V1_STR}/{dominio}/tipos-servicio-recursos/{req.id}",
        headers=headers,
    )
    assert resp.status_code == 200
    assert resp.json()["detail"] == "Requerimiento eliminado"


def test_listar_tipo_servicio_recurso_404_por_servicio_de_otra_empresa(
    client: TestClient,
    create_tipo_servicio_recurso,
    admin_token_headers,
    create_empresa,
    db: Session,
):
    headers, dominio = admin_token_headers
    # empresa del token
    empresa_token = db.exec(select(Empresa).where(Empresa.dominio == dominio)).first()
    assert empresa_token

    # crear requerimiento en OTRA empresa
    empresa_2 = create_empresa()
    req = create_tipo_servicio_recurso(empresa_id=empresa_2.id)

    resp = client.get(
        f"{settings.API_V1_STR}/{dominio}/tipos-servicio-recursos/?tipo_servicio_id={req.tipo_servicio_id}",
        headers=headers,
    )
    assert resp.status_code == 404
