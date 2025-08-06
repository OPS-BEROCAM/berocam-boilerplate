from app.schemas.servicio_asignado import ServicioAsignadoCreate, EstadoValidacion, EstadoConfirmacion
from app.crud.servicio_asignado import crud_servicio_asignado
from datetime import date, time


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
        estado_confirmacion=EstadoConfirmacion.pendiente
    )

    asignado = crud_servicio_asignado.create(db, obj_in=data)

    assert asignado.empresa_id == empresa.id
    assert asignado.zona_id == zona.id
    assert asignado.tipo_servicio_id == servicio.id
    assert asignado.duracion_total == 120
    assert asignado.estado_validacion.value == EstadoValidacion.valido.value
