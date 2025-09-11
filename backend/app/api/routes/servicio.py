from fastapi import APIRouter, Depends, Path, HTTPException
from sqlalchemy.orm import Session
from uuid import UUID
from typing import List

from app.schemas.servicio import ServicioCreate, ServicioOut, ServicioUpdate
from app.schemas.opcion_servicio import (OpcionServicioCreate, OpcionServicioRead, OpcionServicioUpdate)
from app.api.deps import get_db, get_empresa_actual
from app import crud

# Ruta incluye el dominio de empresa como path variable
router = APIRouter(prefix="/servicios", tags=["servicios"])

# GET /{dominio}/servicios
@router.get("/", response_model=List[ServicioOut])
def listar_servicios(
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual)
):
    return crud.crud_servicio.get_multi_by_empresa(db, empresa.id)

# POST /{dominio}/servicios
@router.post("/", response_model=ServicioOut)
def crear_servicio(
    servicio_in: ServicioCreate,
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual)
):
    return crud.crud_servicio.create(db, servicio_in, empresa.id)

# GET /{dominio}/servicios/{servicio_id}
@router.get("/{servicio_id}", response_model=ServicioOut)
def obtener_servicio(
    servicio_id: UUID,
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual)
):
    servicio = crud.crud_servicio.get(db, servicio_id)
    if servicio is None or servicio.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="Servicio no encontrado")
    return servicio

# PUT /{dominio}/servicios/{servicio_id}
@router.put("/{servicio_id}", response_model=ServicioOut)
def actualizar_servicio(
    servicio_id: UUID,
    servicio_in: ServicioUpdate,
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual),
):
    servicio = crud.crud_servicio.get(db, servicio_id)
    if servicio is None or servicio.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="Servicio no encontrado")
    return crud.crud_servicio.update(db, servicio, servicio_in)

# DELETE /{dominio}/servicios/{servicio_id}
@router.delete("/{servicio_id}")
def eliminar_servicio(
    servicio_id: UUID,
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual),
):
    servicio = crud.crud_servicio.get(db, servicio_id)
    if servicio is None or servicio.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="Servicio no encontrado")
    crud.crud_servicio.remove(db, servicio_id)
    return {"detail": "Servicio eliminado"}

# =========================
# Opciones del servicio
# =========================

# GET /{dominio}/servicios/{servicio_id}/opciones
@router.get("/{servicio_id}/opciones", response_model=List[OpcionServicioRead])
def listar_opciones_de_servicio(
    servicio_id: UUID,
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual),
):
    servicio = crud.crud_servicio.get(db, servicio_id)
    if not servicio or servicio.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="Servicio no encontrado")
    return crud.crud_opcion_servicio.get_multi_by_servicio(db, servicio_id)

# POST /{dominio}/servicios/{servicio_id}/opciones
@router.post("/{servicio_id}/opciones", response_model=OpcionServicioRead)
def crear_opcion_en_servicio(
    servicio_id: UUID,
    data: OpcionServicioUpdate,  # mismos campos base (descripcion, regla_precio, activo); el servicio_id viene por path
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual),
):
    servicio = crud.crud_servicio.get(db, servicio_id)
    if not servicio or servicio.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="Servicio no encontrado")

    payload = OpcionServicioCreate(servicio_id=servicio_id, **data.model_dump())
    return crud.crud_opcion_servicio.create(db, payload)