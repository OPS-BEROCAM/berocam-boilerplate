from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from uuid import UUID
from typing import List
from fastapi import status
from sqlalchemy.exc import SQLAlchemyError

from app.api.deps import get_empresa_actual,get_db
from app.models.empresa import Empresa
from app.schemas.cliente import ClienteCreate, ClienteOut, ClienteUpdate,ClienteConContactoCreate
from app.schemas.contacto import ContactoCreate
from app.crud.cliente import crud_cliente
from app.crud.contacto import crud_contacto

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


    # Verificación por documento
    existente = crud_cliente.get_by_doc(db, cliente_in.numero_documento, empresa.id)
    if existente:
        raise HTTPException(status_code=409, detail="Ya existe un cliente con ese documento")
    

    # Verificación por email 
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
    
@router.get("/usuario/{user_id}", response_model=List[ClienteOut])
def obtener_clientes_por_usuario(
    user_id: UUID,
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    clientes = crud_cliente.get_by_user_id(db, user_id, empresa.id)
  
  
    return clientes

@router.post("/crear_con_contacto", response_model=ClienteOut, status_code=status.HTTP_201_CREATED)
def crear_cliente_con_contacto(
    datos: ClienteConContactoCreate,
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):  
    print(f"Datos de cliente: {datos}")
    try:
        
        # Verificación por documento
        print(f"Empresa ID: {empresa.id}")
        existente = crud_cliente.get_by_doc(db, datos.numero_documento, empresa.id)
        
        if existente:
            raise HTTPException(status_code=409, detail="Ya existe un cliente con ese documento")

        # Crear cliente
        datos_sin_user = datos.model_dump(exclude={"user_id"})
        cliente_in = ClienteCreate(**datos_sin_user)   
        cliente = crud_cliente.create(db, cliente_in, empresa.id)
        print(f"Datos de cliente: {cliente_in}" )      
        # Crear contacto principal a partir de user_idz
        contacto_data = {
            "cliente_id": cliente.id,
            "user_id": datos.user_id,
            "principal": True,
        }
        contacto_data_pydantic = ContactoCreate(**contacto_data)
        print(f"Datos de contacto: {contacto_data_pydantic}" )
        crud_contacto.create_contacto(db, contacto_data_pydantic)
        # Commit automático al salir del with (si no hay errores)
        db.commit()
        return cliente

    except SQLAlchemyError as e:
        db.rollback()
        raise HTTPException(status_code=500, detail="Error al crear cliente y contacto" + str(e))


@router.delete("/{cliente_id}/contacto/{contacto_id}", status_code=204)
def quitar_contacto_de_cliente(
    cliente_id: UUID,
    contacto_id: UUID,
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    cliente = crud_cliente.get(db, cliente_id, empresa.id)
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente no encontrado")

    contacto = crud_contacto.get_contacto(db, contacto_id)
    if not contacto or contacto.cliente_id != cliente_id:
        raise HTTPException(status_code=404, detail="Contacto no asociado a este cliente")

    crud_contacto.delete_contacto(db, contacto)
    # Verificamos si es contacto principal (si usas esa lógica)
    if contacto.principal:
        # Baja lógica del cliente
        crud_cliente.dar_de_baja(db, cliente)
   
        
