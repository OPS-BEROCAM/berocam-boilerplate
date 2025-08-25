from datetime import date, time
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.schemas.servicio_asignado import (
    ServicioAsignadoCreate,
    EstadoValidacion,
    EstadoConfirmacion,
)
from app.schemas.tipo_servicio_recurso import TipoServicioRecursoCreate
from app.crud.servicio_asignado import crud_servicio_asignado as servicio_asignado
from app.crud.tipo_servicio_recurso import crud_tipo_servicio_recurso as tipo_servicio_recurso
from app.core.config import settings
from app.models import Empresa


def test_create_servicio_asignado(
    db: Session,
    create_zona,
    create_servicio,
    client: TestClient,
    admin_token_headers,
):
    headers, dominio = admin_token_headers
    empresa = db.exec(select(Empresa).where(Empresa.dominio == dominio)).first()
    assert empresa is not None

    zona = create_zona(empresa_id=empresa.id)
    servicio = create_servicio(empresa_id=empresa.id)

    data = {
        "empresa_id": str(empresa.id),
        "zona_id": str(zona.id),
        "tipo_servicio_id": str(servicio.id),
        "fecha": "2025-09-01",
        "hora_inicio": "09:00",
        "duracion_total": 120,
        "estado_validacion": EstadoValidacion.valido.value,
        "estado_confirmacion": EstadoConfirmacion.pendiente.value,
    }

    response = client.post(
        f"{settings.API_V1_STR}/{dominio}/asignaciones/",
        headers=headers,
        json=data,
    )

    assert response.status_code == 200, response.text
    content = response.json()
    assert UUID(content["empresa_id"]) == empresa.id
    assert UUID(content["zona_id"]) == zona.id
    assert UUID(content["tipo_servicio_id"]) == servicio.id
    assert content["duracion_total"] == 120
    assert content["estado_validacion"] in (
        EstadoValidacion.valido.value,
        EstadoValidacion.advertencia.value,
    )
    assert content["estado_confirmacion"] == EstadoConfirmacion.pendiente.value


def test_get_servicio_asignado(
    client: TestClient,
    admin_token_headers,
    db: Session,
    create_servicio_asignado,
):
    headers, dominio = admin_token_headers
    empresa = db.exec(select(Empresa).where(Empresa.dominio == dominio)).first()
    assert empresa is not None

    asignado = create_servicio_asignado(empresa_id=empresa.id)

    response = client.get(
        f"{settings.API_V1_STR}/{dominio}/asignaciones/{asignado.id}",
        headers=headers,
    )
    assert response.status_code == 200
    content = response.json()
    assert UUID(content["id"]) == asignado.id


def test_update_servicio_asignado(
    client: TestClient,
    admin_token_headers,
    db: Session,
    create_servicio_asignado,
):
    headers, dominio = admin_token_headers
    empresa = db.exec(select(Empresa).where(Empresa.dominio == dominio)).first()
    assert empresa is not None
    asignado = create_servicio_asignado(empresa_id=empresa.id)

    update_data = {
        "zona_id": str(asignado.zona_id),
        "tipo_servicio_id": str(asignado.tipo_servicio_id),
        "fecha": str(asignado.fecha),
        "hora_inicio": asignado.hora_inicio.strftime("%H:%M"),
        "duracion_total": 150,
        "estado_validacion": EstadoValidacion.advertencia.value,
        "estado_confirmacion": asignado.estado_confirmacion.value,
    }

    response = client.put(
        f"{settings.API_V1_STR}/{dominio}/asignaciones/{asignado.id}",
        headers=headers,
        json=update_data,
    )
    assert response.status_code == 200
    content = response.json()
    assert content["duracion_total"] == 150
    assert content["estado_validacion"] == EstadoValidacion.advertencia.value


def test_delete_servicio_asignado(
    client: TestClient,
    admin_token_headers,
    db: Session,
    create_servicio_asignado,
):
    headers, dominio = admin_token_headers
    empresa = db.exec(select(Empresa).where(Empresa.dominio == dominio)).first()
    assert empresa is not None

    asignado = create_servicio_asignado(empresa_id=empresa.id)

    response = client.delete(
        f"{settings.API_V1_STR}/{dominio}/asignaciones/{asignado.id}",
        headers=headers,
    )
    assert response.status_code == 200
    content = response.json()
    assert content["detail"] == "Asignación eliminada"


def test_get_servicio_asignado_not_found(
    client: TestClient,
    admin_token_headers,
):
    headers, dominio = admin_token_headers
    response = client.get(
        f"{settings.API_V1_STR}/{dominio}/asignaciones/{uuid4()}",
        headers=headers,
    )
    assert response.status_code == 404
    content = response.json()
    assert content["detail"] == "Asignación no encontrada"


def test_validar_asignacion_valida(
    db: Session,
    create_empresa,
    create_zona,
    create_servicio,
    create_recurso,
):
    empresa = create_empresa()
    zona = create_zona(empresa_id=empresa.id)
    servicio = create_servicio(empresa_id=empresa.id)

    # 1 recurso disponible en la zona
    create_recurso(empresa_id=empresa.id, zona_id=zona.id)

    # Requerimiento del servicio: 1 técnico, 120 min
    req_in = TipoServicioRecursoCreate(
        tipo_servicio_id=servicio.id,
        duracion=120,
        buffer=0,
        tipo_recurso="tecnico",
        cantidad=1,
    )
    tipo_servicio_recurso.create(db, obj_in=req_in)

    asignacion = ServicioAsignadoCreate(
        empresa_id=empresa.id,
        zona_id=zona.id,
        tipo_servicio_id=servicio.id,
        fecha=date(2025, 9, 1),
        hora_inicio=time(9, 0),
        duracion_total=120,
        estado_validacion=EstadoValidacion.advertencia,
        estado_confirmacion=EstadoConfirmacion.pendiente,
    )

    estado = servicio_asignado.validar_asignacion(
        db=db, empresa_id=empresa.id, asignacion=asignacion
    )

    assert estado in (EstadoValidacion.valido, EstadoValidacion.advertencia)


def test_update_servicio_asignado_conflicto_sin_forzar(
    client: TestClient,
    admin_token_headers,
    db: Session,
    create_servicio_asignado,
):
    """
    Dos asignaciones solapadas, un único recurso requerido (y disponible).
    La segunda actualización debe devolver 409 si el endpoint PUT valida y no se pasa ?forzar=true
    """
    headers, dominio = admin_token_headers
    empresa = db.exec(select(Empresa).where(Empresa.dominio == dominio)).first()
    assert empresa is not None

    # Primera asignación y su contexto
    asignacion1 = create_servicio_asignado(empresa_id=empresa.id)
    # Asegurar requerimiento: cantidad=1 para ese tipo de servicio
    tipo_servicio_recurso.create(
        db,
        obj_in=TipoServicioRecursoCreate(
            tipo_servicio_id=asignacion1.tipo_servicio_id,
            duracion=asignacion1.duracion_total,
            buffer=0,
            tipo_recurso="tecnico",
            cantidad=1,
        ),
    )

    # Segunda asignación en el mismo horario/fecha/zona/tipo (solapa)
    asignacion2 = create_servicio_asignado(
        empresa_id=asignacion1.empresa_id,
        zona_id=asignacion1.zona_id,
        tipo_servicio_id=asignacion1.tipo_servicio_id,
        fecha=asignacion1.fecha,
        hora_inicio=asignacion1.hora_inicio,
    )

    update_data = {
        "zona_id": str(asignacion2.zona_id),
        "tipo_servicio_id": str(asignacion2.tipo_servicio_id),
        "fecha": str(asignacion2.fecha),
        "hora_inicio": asignacion2.hora_inicio.strftime("%H:%M"),
        "duracion_total": asignacion2.duracion_total,
        "estado_validacion": asignacion2.estado_validacion.value,
        "estado_confirmacion": asignacion2.estado_confirmacion.value,
    }

    response = client.put(
        f"{settings.API_V1_STR}/{dominio}/asignaciones/{asignacion2.id}",
        headers=headers,
        json=update_data,
    )

    assert response.status_code == 409
    assert response.json()["detail"].startswith("Asignación en conflicto")


def test_update_servicio_asignado_conflicto_con_forzar(
    client: TestClient,
    admin_token_headers,
    db: Session,
    create_servicio_asignado,
):
    """
    Igual que el test anterior, pero usando ?forzar=true. Debe permitir actualizar.
    """
    headers, dominio = admin_token_headers

    empresa = db.exec(select(Empresa).where(Empresa.dominio == dominio)).first()
    assert empresa is not None
    
    asignacion1 = create_servicio_asignado(empresa_id=empresa.id)
    # Requerimiento para que exista conflicto real si no se forzara
    tipo_servicio_recurso.create(
        db,
        obj_in=TipoServicioRecursoCreate(
            tipo_servicio_id=asignacion1.tipo_servicio_id,
            duracion=asignacion1.duracion_total,
            buffer=0,
            tipo_recurso="tecnico",
            cantidad=1,
        ),
    )

    asignacion2 = create_servicio_asignado(
        empresa_id=asignacion1.empresa_id,
        zona_id=asignacion1.zona_id,
        tipo_servicio_id=asignacion1.tipo_servicio_id,
        fecha=asignacion1.fecha,
        hora_inicio=asignacion1.hora_inicio,  # mismo horario => conflicto
    )

    update_data = {
        "zona_id": str(asignacion2.zona_id),
        "tipo_servicio_id": str(asignacion2.tipo_servicio_id),
        "fecha": str(asignacion2.fecha),
        "hora_inicio": asignacion2.hora_inicio.strftime("%H:%M"),
        "duracion_total": asignacion2.duracion_total,
        "estado_validacion": asignacion2.estado_validacion.value,
        "estado_confirmacion": asignacion2.estado_confirmacion.value,
    }

    response = client.put(
        f"{settings.API_V1_STR}/{dominio}/asignaciones/{asignacion2.id}?forzar=true",
        headers=headers,
        json=update_data,
    )

    assert response.status_code == 200
    content = response.json()
    assert content["id"] == str(asignacion2.id)
    assert content["estado_validacion"] in (
        EstadoValidacion.conflicto.value,
        EstadoValidacion.advertencia.value,
    )
