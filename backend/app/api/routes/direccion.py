
from fastapi import APIRouter, Depends, HTTPException, status, Path
from sqlalchemy.orm import Session
from uuid import UUID
from typing import List

from app.schemas.direccion import (
    DireccionCreate,
    DireccionRead,
    DireccionUpdate,
)
from app.models.empresa import Empresa
from app.api.deps import get_empresa_actual,get_db

from app.crud.direccion import crud_direccion
 

router = APIRouter(prefix="/direcciones", tags=["direccion"])


@router.get("/", response_model=List[DireccionRead])
def listar_direcciones(db: Session = Depends(get_db),empresa: Empresa = Depends(get_empresa_actual)):
    
    if not empresa:
        raise HTTPException(status_code=404, detail="Empresa no encontrada")
    return crud_direccion.get_multi_by_empresa(db, empresa.id)


@router.get("/{id}", response_model=DireccionRead)
def obtener_direccion(id: UUID, db: Session = Depends(get_db),empresa: Empresa = Depends(get_empresa_actual)):
    direccion = crud_direccion.get(db, id)
    if not direccion or direccion.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="Dirección no encontrada en esta empresa")
    return direccion


@router.get("/cuenta/{cuenta_id}", response_model=List[DireccionRead])
def listar_direcciones_por_cuenta(
    cuenta_id: UUID,
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db) 
):
    
    return crud_direccion.get_multi_by_cuenta(db, cuenta_id, empresa.id)


@router.post("/", response_model=DireccionRead, status_code=status.HTTP_201_CREATED)
def crear_direccion(
    direccion_in: DireccionCreate,
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db)
):
     
    return crud_direccion.create(db,direccion_in, empresa.id )


@router.put("/{id}", response_model=DireccionRead)
def actualizar_direccion(
    id: UUID,
    direccion_in: DireccionUpdate,
    db: Session = Depends(get_db),
    empresa: Empresa = Depends(get_empresa_actual)
): 
    db_obj = crud_direccion.get(db, id)
    if not db_obj or db_obj.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="Dirección no encontrada en esta empresa")
    return crud_direccion.update(db, db_obj, direccion_in)


@router.delete("/{id}", response_model=DireccionRead)
def eliminar_direccion( id: UUID, db: Session = Depends(get_db),empresa: Empresa = Depends(get_empresa_actual)):
    db_obj = crud_direccion.get(db, id)
    if not db_obj or db_obj.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="Dirección no encontrada en esta empresa")
    return crud_direccion.remove(db, id)
