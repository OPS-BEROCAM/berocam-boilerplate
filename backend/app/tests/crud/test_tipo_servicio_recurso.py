from app.schemas.tipo_servicio_recurso import TipoServicioRecursoCreate
from app.crud.tipo_servicio_recurso import crud_tipo_servicio_recurso
from uuid import uuid4


def test_create_tipo_servicio_recurso(db, create_servicio):
    servicio = create_servicio()

    data = TipoServicioRecursoCreate(
        tipo_servicio_id=servicio.id,
        duracion=90,
        buffer=15,
        tipo_recurso="técnico",
        cantidad=2
    )

    tipo_recurso = crud_tipo_servicio_recurso.create(db, obj_in=data)

    assert tipo_recurso.tipo_servicio_id == servicio.id
    assert tipo_recurso.duracion == 90
    assert tipo_recurso.buffer == 15
    assert tipo_recurso.tipo_recurso == "técnico"
    assert tipo_recurso.cantidad == 2
