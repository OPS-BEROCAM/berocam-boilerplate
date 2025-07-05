from fastapi import APIRouter, Depends, HTTPException, Path
from sqlalchemy.orm import Session
from typing import List
from uuid import UUID

from app.schemas.orden_servicio import (
    OrdenServicioCreate,
    OrdenServicioRead,
    OrdenServicioUpdate,
)
from app.api.deps import get_db, get_current_user, get_empresa_actual
from app.models.user import User
from app.models.empresa import Empresa
from app.crud.orden_servicio import crud_orden_servicio

router = APIRouter(
    prefix="/ordenes-servicio",
    tags=["orden_servicio"]
)

# Crear una nueva orden
@router.post("/", response_model=OrdenServicioRead)
def crear_orden_servicio(
    *,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    empresa: Empresa = Depends(get_empresa_actual),
    orden_in: OrdenServicioCreate
):
    return crud_orden_servicio.create(db, orden_in, user_id=user.id, empresa_id=empresa.id)

# Listar todas las órdenes de la empresa actual
@router.get("/", response_model=List[OrdenServicioRead])
def listar_ordenes_servicio(
    db: Session = Depends(get_db),
    empresa: Empresa = Depends(get_empresa_actual)
):
    return crud_orden_servicio.get_all_by_empresa(db, empresa_id=empresa.id)

# Obtener una orden por su ID
@router.get("/{orden_id}", response_model=OrdenServicioRead)
def obtener_orden_servicio(
    orden_id: UUID = Path(...),
    db: Session = Depends(get_db),
    empresa: Empresa = Depends(get_empresa_actual)
):
    orden = crud_orden_servicio.get_by_id(db, orden_id=orden_id, empresa_id=empresa.id)
    if not orden:
        raise HTTPException(status_code=404, detail="Orden no encontrada")
    return orden

# Actualizar una orden parcialmente
@router.patch("/{orden_id}", response_model=OrdenServicioRead)
def actualizar_orden_servicio(
    orden_in: OrdenServicioUpdate,  
    orden_id: UUID = Path(...),
    db: Session = Depends(get_db),
    empresa: Empresa = Depends(get_empresa_actual)
):
    orden_existente = crud_orden_servicio.get_by_id(db, orden_id=orden_id, empresa_id=empresa.id)
    if not orden_existente:
        raise HTTPException(status_code=404, detail="Orden no encontrada")

    return crud_orden_servicio.update(db,  obj_in=orden_in, orden_id=orden_id, empresa_id=empresa.id)

# Eliminar una orden
@router.delete("/{orden_id}", status_code=204)
def eliminar_orden_servicio(
    orden_id: UUID = Path(...),
    db: Session = Depends(get_db),
    empresa: Empresa = Depends(get_empresa_actual)
):
    orden = crud_orden_servicio.get_by_id(db, orden_id=orden_id, empresa_id=empresa.id)
    if not orden:
        raise HTTPException(status_code=404, detail="Orden no encontrada")

    crud_orden_servicio.remove(db, orden_id=orden_id)

# Listar todas las órdenes de un cliente de esta empresa
@router.get("/cliente/{cliente_id}", response_model=List[OrdenServicioRead])
def listar_ordenes_por_cliente(
    cliente_id: UUID = Path(...),
    db: Session = Depends(get_db),
    empresa: Empresa = Depends(get_empresa_actual)
):
    return crud_orden_servicio.get_all_by_cliente(db, cliente_id=cliente_id, empresa_id=empresa.id)
