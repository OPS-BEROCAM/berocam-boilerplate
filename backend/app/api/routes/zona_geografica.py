from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from uuid import UUID
from typing import List

from app.schemas.zona_geografica import ZonaGeograficaCreate, ZonaGeograficaRead, ZonaGeograficaUpdate
from app.api.deps import get_db, get_empresa_actual
from app import crud

router = APIRouter(prefix="/zonas-geograficas", tags=["zonas-geograficas"])

# GET /zonas-geograficas
@router.get("/", response_model=List[ZonaGeograficaRead])
def listar_zonas(
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual)
):
    return crud.crud_zona_geografica.get_multi(db, empresa.id)

# POST /zonas-geograficas
@router.post("/", response_model=ZonaGeograficaRead)
def crear_zona(
    zona_in: ZonaGeograficaCreate,
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual)
):
    return crud.crud_zona_geografica.create(db, obj_in=zona_in, empresa_id=empresa.id)

# GET /zonas-geograficas/{zona_id}
@router.get("/{zona_id}", response_model=ZonaGeograficaRead)
def obtener_zona(
    zona_id: UUID,
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual)
):
    zona = crud.crud_zona_geografica.get(db, zona_id)
    if zona is None or zona.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="Zona no encontrada")
    return zona

# PUT /zonas-geograficas/{zona_id}
@router.put("/{zona_id}", response_model=ZonaGeograficaRead)
def actualizar_zona(
    zona_id: UUID,
    zona_in: ZonaGeograficaUpdate,
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual)
):
    zona = crud.crud_zona_geografica.get(db, zona_id)
    if zona is None or zona.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="Zona no encontrada")
    return crud.crud_zona_geografica.update(db, db_obj=zona, obj_in=zona_in)

# DELETE /zonas-geograficas/{zona_id}
@router.delete("/{zona_id}")
def eliminar_zona(
    zona_id: UUID,
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual)
):
    zona = crud.crud_zona_geografica.get(db, zona_id)
    if zona is None or zona.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="Zona no encontrada")
    crud.crud_zona_geografica.remove(db, id=zona_id)
    return {"detail": "Zona geográfica eliminada"}
