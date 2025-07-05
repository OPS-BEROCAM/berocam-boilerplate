from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from uuid import UUID
from typing import List

 
from app.api.deps import get_empresa_actual,get_db
from app.models.empresa import Empresa
from app.schemas.cliente import ClienteCreate, ClienteOut, ClienteUpdate
from app.crud.cliente import crud_cliente

router = APIRouter(prefix="/clientes", tags=["clientes"])

@router.get("/", response_model=List[ClienteOut])
def listar_clientes(
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    print(f"Empresa ID: {empresa.id}")   
    return crud_cliente.get_all(db, empresa.id)


@router.get("/documento/{numero_documento}", response_model=ClienteOut)
def obtener_cliente_by_doc(
    numero_documento: str,
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db)
):
    cliente = crud_cliente.get_by_doc(db, numero_documento, empresa.id)
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente no encontrado")
    return cliente

@router.get("/{cliente_id}", response_model=ClienteOut)
def obtener_cliente(
    cliente_id: UUID,
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    cliente = crud_cliente.get(db, cliente_id, empresa.id)
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente no encontrado")
    return cliente

@router.post("/", response_model=ClienteOut)
def crear_cliente(
    cliente_in: ClienteCreate,
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    if not empresa:
        raise HTTPException(status_code=404, detail="Empresa no encontrada")

    return crud_cliente.create(db, cliente_in, empresa.id)


@router.put("/{cliente_id}", response_model=ClienteOut)
def actualizar_cliente(
    cliente_id: UUID,
    cliente_in: ClienteUpdate,
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    cliente = crud_cliente.get(db, cliente_id, empresa.id)
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente no encontrado")
    return crud_cliente.update(db, cliente, cliente_in)


@router.delete("/{cliente_id}", status_code=204)
def eliminar_cliente(
    cliente_id: UUID,
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    cliente = crud_cliente.get(db, cliente_id, empresa.id)
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente no encontrado")
    crud_cliente.remove(db, cliente)
    
@router.get("/usuario/{user_id}", response_model=ClienteOut)
def obtener_cliente_por_usuario(
    user_id: UUID,
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    cliente = crud_cliente.get_by_user_id(db, user_id, empresa.id)
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente no encontrado para ese usuario")
    return cliente