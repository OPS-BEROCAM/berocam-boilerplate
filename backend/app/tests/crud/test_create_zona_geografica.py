from app.schemas.zona_geografica import ZonaGeograficaCreate
from app.crud.zona_geografica import crud_zona_geografica
from uuid import uuid4
from datetime import time


def test_create_zona_geografica(db, create_empresa):
    empresa = create_empresa()
    data = ZonaGeograficaCreate(
        nombre="Zona Norte",
        jornada_inicio=time(9, 0),
        jornada_fin=time(17, 0),
        empresa_id=empresa.id
    )

    zona = crud_zona_geografica.create(db, obj_in=data)

    assert zona.nombre == "Zona Norte"
    assert zona.empresa_id == empresa.id
