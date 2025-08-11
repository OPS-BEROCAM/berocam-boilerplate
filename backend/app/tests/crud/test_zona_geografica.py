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

    zona = crud_zona_geografica.create(db, obj_in=data, empresa_id=empresa.id)

    assert zona.nombre == "Zona Norte"
    assert zona.empresa_id == empresa.id

def test_create_zona_hora_fin_antes_que_inicio(db, create_empresa):
    empresa = create_empresa()
    data = ZonaGeograficaCreate(
        nombre="Zona Error",
        jornada_inicio=time(17, 0),
        jornada_fin=time(9, 0),
        empresa_id=empresa.id
    )

    zona = crud_zona_geografica.create(db, obj_in=data, empresa_id=empresa.id)

    # Esto pasará si no hay validación... ¿deberíamos implementar una validación si esto no es válido?
    assert zona.jornada_inicio == time(17, 0)
    assert zona.jornada_fin == time(9, 0)