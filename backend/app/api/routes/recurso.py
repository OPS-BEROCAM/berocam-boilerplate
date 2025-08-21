from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from uuid import UUID
from typing import List

from app.schemas.recurso import RecursoCreate, RecursoRead, RecursoUpdate
from app.api.deps import get_db, get_empresa_actual
from app import crud

router = APIRouter(prefix="/recursos", tags=["recursos"])

# GET /recursos
@router.get("/", response_model=List[RecursoRead])
def listar_recursos(
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual)
):
    return crud.crud_recurso.get_by_empresa(db, empresa.id)

# POST /recursos
@router.post("/", response_model=RecursoRead)
def crear_recurso(
    recurso_in: RecursoCreate,
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual)
):
    # Ignoramos el empresa_id que venga en el body, lo sobrescribimos
    return crud.crud_recurso.create(db, obj_in=recurso_in, empresa_id=empresa.id)

# GET /recursos/{recurso_id}
@router.get("/{recurso_id}", response_model=RecursoRead)
def obtener_recurso(
    recurso_id: UUID,
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual)
):
    recurso = crud.crud_recurso.get(db, recurso_id)
    if recurso is None or recurso.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="Recurso no encontrado")
    return recurso

# PUT /recursos/{recurso_id}
@router.put("/{recurso_id}", response_model=RecursoRead)
def actualizar_recurso(
    recurso_id: UUID,
    recurso_in: RecursoUpdate,
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual)
):
    recurso = crud.crud_recurso.get(db, recurso_id)
    if recurso is None or recurso.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="Recurso no encontrado")
    return crud.crud_recurso.update(db, db_obj=recurso, obj_in=recurso_in)

# DELETE /recursos/{recurso_id}
@router.delete("/{recurso_id}")
def eliminar_recurso(
    recurso_id: UUID,
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual)
):
    recurso = crud.crud_recurso.get(db, recurso_id)
    if recurso is None or recurso.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="Recurso no encontrado")
    crud.crud_recurso.remove(db, id=recurso_id)
    return {"detail": "Recurso eliminado"}
