from app.schemas.recurso import RecursoCreate
from app.crud.recurso import crud_recurso
from datetime import date
from uuid import uuid4


def test_create_recurso(db, create_empresa, create_zona):
    empresa = create_empresa()
    zona = create_zona(empresa_id=empresa.id)

    data = RecursoCreate(
        empresa_id=empresa.id,
        zona_id=zona.id,
        nombre="Vehículo 1",
        tipo_recurso="vehiculo",
        periodo_inicio=date(2025, 1, 1),
        periodo_fin=date(2025, 12, 31)
    )

    recurso = crud_recurso.create(db, obj_in=data)

    assert recurso.empresa_id == empresa.id
    assert recurso.zona_id == zona.id
    assert recurso.nombre == "Vehículo 1"
    assert recurso.tipo_recurso == "vehiculo"

