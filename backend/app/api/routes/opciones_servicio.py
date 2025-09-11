# app/api/routes/opciones_servicio.py
from fastapi import APIRouter, Depends, HTTPException, Path
from sqlalchemy.orm import Session
from uuid import UUID
from typing import List

from app.schemas.opcion_servicio import (
    OpcionServicioCreate, OpcionServicioUpdate, OpcionServicioRead
)
from app.api.deps import get_db, get_empresa_actual
from app import crud

router = APIRouter(prefix="/opciones-servicio", tags=["opciones-servicio"])

# GET /servicios/{servicio_id}/opciones
@router.get("/servicios/{servicio_id}/opciones", response_model=List[OpcionServicioRead])
def listar_opciones_por_servicio(
    servicio_id: UUID,
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual)
):
    servicio = crud.crud_servicio.get(db, servicio_id)
    if not servicio or servicio.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="Servicio no encontrado")
    return crud.crud_opcion_servicio.get_multi_by_servicio(db, servicio_id)

# POST /servicios/{servicio_id}/opciones
@router.post("/servicios/{servicio_id}/opciones", response_model=OpcionServicioRead)
def crear_opcion(
    servicio_id: UUID,
    data: OpcionServicioUpdate,  # usa los campos base; servicio_id viene por path
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual)
):
    servicio = crud.crud_servicio.get(db, servicio_id)
    if not servicio or servicio.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="Servicio no encontrado")
    payload = OpcionServicioCreate(servicio_id=servicio_id, **data.model_dump())
    return crud.crud_opcion_servicio.create(db, payload)

# GET /opciones-servicio/{opcion_id}
@router.get("/{opcion_id}", response_model=OpcionServicioRead)
def obtener_opcion(
    opcion_id: UUID,
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual)
):
    op = crud.crud_opcion_servicio.get(db, opcion_id)
    if not op:
        raise HTTPException(status_code=404, detail="Opción no encontrada")
    srv = crud.crud_servicio.get(db, op.servicio_id)
    if not srv or srv.empresa_id != empresa.id:
        raise HTTPException(status_code=403, detail="Acceso no autorizado")
    return op

# PUT /opciones-servicio/{opcion_id}
@router.put("/{opcion_id}", response_model=OpcionServicioRead)
def actualizar_opcion(
    opcion_id: UUID,
    data: OpcionServicioUpdate,
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual)
):
    op = crud.crud_opcion_servicio.get(db, opcion_id)
    if not op:
        raise HTTPException(status_code=404, detail="Opción no encontrada")
    srv = crud.crud_servicio.get(db, op.servicio_id)
    if not srv or srv.empresa_id != empresa.id:
        raise HTTPException(status_code=403, detail="Acceso no autorizado")
    return crud.crud_opcion_servicio.update(db, op, data)

# DELETE /opciones-servicio/{opcion_id}
@router.delete("/{opcion_id}")
def eliminar_opcion(
    opcion_id: UUID,
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual)
):
    op = crud.crud_opcion_servicio.get(db, opcion_id)
    if not op:
        raise HTTPException(status_code=404, detail="Opción no encontrada")
    srv = crud.crud_servicio.get(db, op.servicio_id)
    if not srv or srv.empresa_id != empresa.id:
        raise HTTPException(status_code=403, detail="Acceso no autorizado")
    crud.crud_opcion_servicio.remove(db, opcion_id)
    return {"detail": "Opción eliminada"}
