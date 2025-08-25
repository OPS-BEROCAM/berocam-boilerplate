from fastapi import APIRouter, Depends, HTTPException, Path
from sqlalchemy.orm import Session
from uuid import UUID
from typing import List

from app.api.deps import get_db, get_current_user, get_empresa_actual
from app.models.empresa import Empresa
from app.models.user import User
from app.schemas.detalle_orden_servicio import (
    DetalleOrdenServicioCreate,
    DetalleOrdenServicioRead,
    DetalleOrdenServicioUpdate,
)
from app.crud.detalle_orden_servicio import crud_detalle_orden_servicio

router = APIRouter(
    prefix="/ordenes-servicio/detalle",
    tags=["DetalleOrdenServicio"]
)

# Crear un nuevo detalle de orden de servicio
@router.post("/", response_model=DetalleOrdenServicioRead)
def crear_detalle_orden_servicio(
    *,
    detalle_in: DetalleOrdenServicioCreate,
    db: Session = Depends(get_db),
    empresa: Empresa = Depends(get_empresa_actual),
    user: User = Depends(get_current_user)
):
    creados = crud_detalle_orden_servicio.create_many_for_orden(
        db, orden_id=detalle_in.orden_id, empresa_id=empresa.id,
        detalles=[detalle_in],
    )
    return creados[0]

# Obtener todos los detalles de una orden concreta
@router.get("/orden/{orden_id}", response_model=List[DetalleOrdenServicioRead])
def listar_detalles_por_orden(
    orden_id: UUID = Path(...),
    db: Session = Depends(get_db),
    empresa: Empresa = Depends(get_empresa_actual),
):
    return crud_detalle_orden_servicio.get_by_orden(db, orden_id=orden_id, empresa_id=empresa.id)

# Actualizar un detalle existente
@router.patch("/{detalle_id}", response_model=DetalleOrdenServicioRead)
def actualizar_detalle_orden_servicio(
    detalle_id: UUID = Path(...),
    detalle_in: DetalleOrdenServicioUpdate = ...,
    db: Session = Depends(get_db),
    empresa: Empresa = Depends(get_empresa_actual),
):
    return crud_detalle_orden_servicio.update(db, detalle_id=detalle_id, obj_in=detalle_in, empresa_id=empresa.id)

# Eliminar un detalle
@router.delete("/{detalle_id}", status_code=204)
def eliminar_detalle_orden_servicio(
    detalle_id: UUID = Path(...),
    db: Session = Depends(get_db),
    empresa: Empresa = Depends(get_empresa_actual),
):
    crud_detalle_orden_servicio.remove(db, detalle_id=detalle_id, empresa_id=empresa.id)
