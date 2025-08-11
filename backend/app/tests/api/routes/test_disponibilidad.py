from datetime import date
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.core.config import settings
from app.models import Empresa
from app.schemas.tipo_servicio_recurso import TipoServicioRecursoCreate
from app import crud


def _crear_requerimiento_basico(db: Session, tipo_servicio_id: UUID):
    """
    Crea un requerimiento básico para el tipo de servicio:
    1 técnico, 60 min de duración y 0 de buffer.
    """
    req_in = TipoServicioRecursoCreate(
        tipo_servicio_id=tipo_servicio_id,
        tipo_recurso="tecnico",
        cantidad=1,
        duracion=60,
        buffer=0,
    )
    return crud.crud_tipo_servicio_recurso.create(db, obj_in=req_in)


def test_consultar_disponibilidad_ok(
    client: TestClient,
    db: Session,
    create_zona,
    create_servicio,
    create_recurso,
    admin_token_headers,
):
    headers, dominio = admin_token_headers
    empresa = db.exec(select(Empresa).where(Empresa.dominio == dominio)).first()
    assert empresa is not None

    # Zona, servicio y recurso en la misma empresa/zona
    zona = create_zona(empresa_id=empresa.id)
    servicio = create_servicio(empresa_id=empresa.id)
    create_recurso(empresa_id=empresa.id, zona_id=zona.id)

    # Requerimiento básico para ese servicio
    _crear_requerimiento_basico(db, servicio.id)

    # Consultar disponibilidad para hoy (podría ser una fecha fija)
    resp = client.get(
        f"{settings.API_V1_STR}/{dominio}/disponibilidad",
        headers=headers,
        params={
            "zona_id": str(zona.id),
            "tipo_servicio_id": str(servicio.id),
            "fecha": date.today().isoformat(),
        },
    )

    assert resp.status_code == 200, resp.text
    data = resp.json()

    # Estructura base
    assert data["fecha"] == date.today().isoformat()
    assert UUID(data["zona_id"]) == zona.id
    assert UUID(data["tipo_servicio_id"]) == servicio.id
    assert isinstance(data["duracion_minutos"], int)
    assert isinstance(data["disponibilidad"], list)

    # Debe haber como mínimo algún bloque o, si no lo hay,
    # al menos validar formato de los elementos cuando existan.
    for bloque in data["disponibilidad"]:
        assert "hora_inicio" in bloque and isinstance(bloque["hora_inicio"], str)
        assert "hora_fin" in bloque and isinstance(bloque["hora_fin"], str)
        assert bloque["estado"] in ("valido", "advertencia")


def test_consultar_disponibilidad_404_zona_otra_empresa(
    client: TestClient,
    db: Session,
    create_empresa,
    create_zona,
    create_servicio,
    create_recurso,
    admin_token_headers,
):
    headers, dominio = admin_token_headers
    empresa_headers = db.exec(select(Empresa).where(Empresa.dominio == dominio)).first()
    assert empresa_headers is not None

    # Servicio en la empresa del header
    servicio = create_servicio(empresa_id=empresa_headers.id)
    _crear_requerimiento_basico(db, servicio.id)

    # Zona en OTRA empresa
    otra_empresa = create_empresa()
    zona_otra = create_zona(empresa_id=otra_empresa.id)
    create_recurso(empresa_id=otra_empresa.id, zona_id=zona_otra.id)

    resp = client.get(
        f"{settings.API_V1_STR}/{dominio}/disponibilidad",
        headers=headers,
        params={
            "zona_id": str(zona_otra.id),
            "tipo_servicio_id": str(servicio.id),
            "fecha": date.today().isoformat(),
        },
    )

    assert resp.status_code == 404
    assert resp.json()["detail"] == "Zona no válida"


def test_consultar_disponibilidad_404_tipo_servicio_otra_empresa(
    client: TestClient,
    db: Session,
    create_empresa,
    create_zona,
    create_servicio,
    create_recurso,
    admin_token_headers,
):
    headers, dominio = admin_token_headers
    empresa_headers = db.exec(select(Empresa).where(Empresa.dominio == dominio)).first()
    assert empresa_headers is not None

    # Zona y recurso en la empresa del header
    zona = create_zona(empresa_id=empresa_headers.id)
    create_recurso(empresa_id=empresa_headers.id, zona_id=zona.id)

    # Tipo de servicio en OTRA empresa
    otra_empresa = create_empresa()
    servicio_otra = create_servicio(empresa_id=otra_empresa.id)
    _crear_requerimiento_basico(db, servicio_otra.id)

    resp = client.get(
        f"{settings.API_V1_STR}/{dominio}/disponibilidad",
        headers=headers,
        params={
            "zona_id": str(zona.id),
            "tipo_servicio_id": str(servicio_otra.id),
            "fecha": date.today().isoformat(),
        },
    )

    assert resp.status_code == 404
    assert resp.json()["detail"] == "Tipo de servicio no válido"


def test_consultar_disponibilidad_400_sin_requerimientos(
    client: TestClient,
    db: Session,
    create_zona,
    create_servicio,
    create_recurso,
    admin_token_headers,
):
    headers, dominio = admin_token_headers
    empresa = db.exec(select(Empresa).where(Empresa.dominio == dominio)).first()
    assert empresa is not None

    # Zona, servicio y recurso en la empresa pero SIN requerimientos creados
    zona = create_zona(empresa_id=empresa.id)
    servicio = create_servicio(empresa_id=empresa.id)
    create_recurso(empresa_id=empresa.id, zona_id=zona.id)

    resp = client.get(
        f"{settings.API_V1_STR}/{dominio}/disponibilidad",
        headers=headers,
        params={
            "zona_id": str(zona.id),
            "tipo_servicio_id": str(servicio.id),
            "fecha": date.today().isoformat(),
        },
    )

    assert resp.status_code == 400
    assert resp.json()["detail"] == "Tipo de servicio sin requerimientos definidos"
