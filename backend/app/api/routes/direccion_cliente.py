
from fastapi import APIRouter, Depends, HTTPException, status, Path
from sqlalchemy.orm import Session
from uuid import UUID
from typing import List

from app.schemas.direccion_cliente import (
    DireccionClienteCreate,
    DireccionClienteRead,
    DireccionClienteUpdate,
)
from app.models.empresa import Empresa
from app.api.deps import get_empresa_actual,get_db

from app.crud.direccion_cliente import crud_direccion_cliente
 

router = APIRouter(prefix="/direcciones", tags=["direccion_cliente"])


@router.get("/", response_model=List[DireccionClienteRead])
def listar_direcciones(db: Session = Depends(get_db),empresa: Empresa = Depends(get_empresa_actual)):
    
    if not empresa:
        raise HTTPException(status_code=404, detail="Empresa no encontrada")
    return crud_direccion_cliente.get_multi_by_empresa(db, empresa.id)


@router.get("/{id}", response_model=DireccionClienteRead)
def obtener_direccion(id: UUID, db: Session = Depends(get_db),empresa: Empresa = Depends(get_empresa_actual)):
    direccion = crud_direccion_cliente.get(db, id)
    if not direccion or direccion.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="Dirección no encontrada en esta empresa")
    return direccion


@router.get("/cliente/{cliente_id}", response_model=List[DireccionClienteRead])
def listar_direcciones_por_cliente(
    cliente_id: UUID,
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db) 
):
    
    return crud_direccion_cliente.get_multi_by_cliente(db, cliente_id, empresa.id)


@router.post("/", response_model=DireccionClienteRead, status_code=status.HTTP_201_CREATED)
def crear_direccion(
    direccion_in: DireccionClienteCreate,
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db)
):
    print(f"Empresa ID: {empresa.id}")
    return crud_direccion_cliente.create(db,direccion_in, empresa.id )


@router.put("/{id}", response_model=DireccionClienteRead)
def actualizar_direccion(
    id: UUID,
    direccion_in: DireccionClienteUpdate,
    db: Session = Depends(get_db),
    empresa: Empresa = Depends(get_empresa_actual)
): 
    db_obj = crud_direccion_cliente.get(db, id)
    if not db_obj or db_obj.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="Dirección no encontrada en esta empresa")
    return crud_direccion_cliente.update(db, db_obj, direccion_in)


@router.delete("/{id}", response_model=DireccionClienteRead)
def eliminar_direccion( id: UUID, db: Session = Depends(get_db),empresa: Empresa = Depends(get_empresa_actual)):
    db_obj = crud_direccion_cliente.get(db, id)
    if not db_obj or db_obj.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="Dirección no encontrada en esta empresa")
    return crud_direccion_cliente.remove(db, id)
