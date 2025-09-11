# app/api/routes/requisitos_opcion.py  (sustituye al actual tipos-servicio-recursos)
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from uuid import UUID
from typing import List

from pydantic import BaseModel

from app.schemas.tipo_servicio_recurso import (
    TipoServicioRecursoCreate, TipoServicioRecursoRead, TipoServicioRecursoUpdate
)
from app.api.deps import get_db, get_empresa_actual
from app import crud

router = APIRouter(prefix="/requisitos-opcion", tags=["requisitos-opcion"])

# ----------------------------
# por query param
# ----------------------------
# GET /requisitos-opcion?opcion_servicio_id=...
@router.get("/", response_model=List[TipoServicioRecursoRead])
def listar_requisitos(
    opcion_servicio_id: UUID,
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual)
):
    opcion = crud.crud_opcion_servicio.get(db, opcion_servicio_id)
    if not opcion:
        raise HTTPException(status_code=404, detail="Opción no encontrada")
    servicio = crud.crud_servicio.get(db, opcion.servicio_id)
    if not servicio or servicio.empresa_id != empresa.id:
        raise HTTPException(status_code=403, detail="Acceso no autorizado")
    return crud.crud_tipo_servicio_recurso.get_by_opcion(db, opcion_servicio_id)

# POST /requisitos-opcion  (requiere opcion_servicio_id en el body)
@router.post("/", response_model=TipoServicioRecursoRead)
def crear_requisito(
    req_in: TipoServicioRecursoCreate,
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual)
):
    opcion = crud.crud_opcion_servicio.get(db, req_in.opcion_servicio_id)
    if not opcion:
        raise HTTPException(status_code=404, detail="Opción no encontrada")
    servicio = crud.crud_servicio.get(db, opcion.servicio_id)
    if not servicio or servicio.empresa_id != empresa.id:
        raise HTTPException(status_code=403, detail="Acceso no autorizado")
    return crud.crud_tipo_servicio_recurso.create(db, req_in)

# GET /requisitos-opcion/{id}
@router.get("/{requisito_id}", response_model=TipoServicioRecursoRead)
def obtener_requisito(
    requisito_id: UUID,
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual)
):
    req = crud.crud_tipo_servicio_recurso.get(db, requisito_id)
    if not req:
        raise HTTPException(status_code=404, detail="Requisito no encontrado")
    opcion = crud.crud_opcion_servicio.get(db, req.opcion_servicio_id)
    servicio = crud.crud_servicio.get(db, opcion.servicio_id) if opcion else None
    if not servicio or servicio.empresa_id != empresa.id:
        raise HTTPException(status_code=403, detail="Acceso no autorizado")
    return req

# PUT /requisitos-opcion/{id}
@router.put("/{requisito_id}", response_model=TipoServicioRecursoRead)
def actualizar_requisito(
    requisito_id: UUID,
    req_in: TipoServicioRecursoUpdate,
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual)
):
    req = crud.crud_tipo_servicio_recurso.get(db, requisito_id)
    if not req:
        raise HTTPException(status_code=404, detail="Requisito no encontrado")
    opcion = crud.crud_opcion_servicio.get(db, req.opcion_servicio_id)
    servicio = crud.crud_servicio.get(db, opcion.servicio_id) if opcion else None
    if not servicio or servicio.empresa_id != empresa.id:
        raise HTTPException(status_code=403, detail="Acceso no autorizado")
    return crud.crud_tipo_servicio_recurso.update(db, req, req_in)

# DELETE /requisitos-opcion/{id}
@router.delete("/{requisito_id}")
def eliminar_requisito(
    requisito_id: UUID,
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual)
):
    req = crud.crud_tipo_servicio_recurso.get(db, requisito_id)
    if not req:
        raise HTTPException(status_code=404, detail="Requisito no encontrado")
    opcion = crud.crud_opcion_servicio.get(db, req.opcion_servicio_id)
    servicio = crud.crud_servicio.get(db, opcion.servicio_id) if opcion else None
    if not servicio or servicio.empresa_id != empresa.id:
        raise HTTPException(status_code=403, detail="Acceso no autorizado")
    crud.crud_tipo_servicio_recurso.remove(db, requisito_id)
    return {"detail": "Requisito eliminado"}

# ---------------------------------
# variantes RESTful por path
# ---------------------------------

# Body sin opcion_servicio_id (lo tomamos del path)
class RequisitoBody(BaseModel):
    duracion: int
    buffer: int
    tipo_recurso: str
    cantidad: int

# GET /opciones-servicio/{opcion_id}/requisitos
@router.get("/opciones-servicio/{opcion_id}/requisitos", response_model=List[TipoServicioRecursoRead])
def listar_requisitos_por_opcion_path(
    opcion_id: UUID,
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual),
):
    opcion = crud.crud_opcion_servicio.get(db, opcion_id)
    if not opcion:
        raise HTTPException(status_code=404, detail="Opción no encontrada")
    servicio = crud.crud_servicio.get(db, opcion.servicio_id)
    if not servicio or servicio.empresa_id != empresa.id:
        raise HTTPException(status_code=403, detail="Acceso no autorizado")
    return crud.crud_tipo_servicio_recurso.get_by_opcion(db, opcion_id)

# POST /opciones-servicio/{opcion_id}/requisitos
@router.post("/opciones-servicio/{opcion_id}/requisitos", response_model=TipoServicioRecursoRead)
def crear_requisito_en_opcion_path(
    opcion_id: UUID,
    body: RequisitoBody,
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual),
):
    opcion = crud.crud_opcion_servicio.get(db, opcion_id)
    if not opcion:
        raise HTTPException(status_code=404, detail="Opción no encontrada")
    servicio = crud.crud_servicio.get(db, opcion.servicio_id)
    if not servicio or servicio.empresa_id != empresa.id:
        raise HTTPException(status_code=403, detail="Acceso no autorizado")

    payload = TipoServicioRecursoCreate(
        opcion_servicio_id=opcion_id,
        duracion=body.duracion,
        buffer=body.buffer,
        tipo_recurso=body.tipo_recurso,
        cantidad=body.cantidad,
    )
    return crud.crud_tipo_servicio_recurso.create(db, payload)