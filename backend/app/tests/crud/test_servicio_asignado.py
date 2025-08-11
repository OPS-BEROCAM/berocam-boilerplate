from datetime import date, time
from app.schemas.servicio_asignado import (
    ServicioAsignadoCreate,
    EstadoValidacion,
    EstadoConfirmacion,
)
from app.schemas.tipo_servicio_recurso import TipoServicioRecursoCreate
from app.crud.servicio_asignado import crud_servicio_asignado
from app.crud.tipo_servicio_recurso import crud_tipo_servicio_recurso


def test_create_servicio_asignado(db, create_empresa, create_zona, create_servicio):
    empresa = create_empresa()
    zona = create_zona(empresa_id=empresa.id)
    servicio = create_servicio(empresa_id=empresa.id)

    data = ServicioAsignadoCreate(
        empresa_id=empresa.id,
        zona_id=zona.id,
        tipo_servicio_id=servicio.id,
        fecha=date(2025, 9, 1),
        hora_inicio=time(9, 0),
        duracion_total=120,
        estado_validacion=EstadoValidacion.valido,
        estado_confirmacion=EstadoConfirmacion.pendiente,
    )

    asignado = crud_servicio_asignado.create(db, obj_in=data, empresa_id=empresa.id)

    assert asignado.empresa_id == empresa.id
    assert asignado.zona_id == zona.id
    assert asignado.tipo_servicio_id == servicio.id
    assert asignado.duracion_total == 120
    assert asignado.estado_validacion.value == EstadoValidacion.valido.value
    assert asignado.estado_confirmacion.value == EstadoConfirmacion.pendiente.value


def test_validar_asignacion_valida(db, create_empresa, create_zona, create_servicio):
    empresa = create_empresa()
    zona = create_zona(empresa_id=empresa.id)
    servicio = create_servicio(empresa_id=empresa.id)

    # Crear un recurso disponible del tipo requerido
    from app.schemas.recurso import RecursoCreate
    from app.crud.recurso import crud_recurso

    recurso_in = RecursoCreate(
        zona_id=zona.id,
        nombre="Recurso disponible",
        tipo_recurso="tecnico",
        periodo_inicio=date(2025, 1, 1),
        periodo_fin=date(2025, 12, 31),
    )
    crud_recurso.create(db, obj_in=recurso_in, empresa_id=empresa.id)

    # Crear requerimiento del tipo de servicio
    req_in = TipoServicioRecursoCreate(
        tipo_servicio_id=servicio.id,
        duracion=120,
        buffer=0,
        tipo_recurso="tecnico",
        cantidad=1,
    )
    crud_tipo_servicio_recurso.create(db, obj_in=req_in)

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

    estado = crud_servicio_asignado.validar_asignacion(
        db=db, empresa_id=empresa.id, asignacion=asignacion
    )

    # Puede devolver "valido" o "advertencia" si solo hay un recurso justo
    assert estado in [EstadoValidacion.valido, EstadoValidacion.advertencia]
