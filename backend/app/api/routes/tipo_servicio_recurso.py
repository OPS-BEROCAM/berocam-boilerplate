from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from uuid import UUID
from typing import List

from app.schemas.tipo_servicio_recurso import TipoServicioRecursoCreate, TipoServicioRecursoRead, TipoServicioRecursoUpdate
from app.api.deps import get_db, get_empresa_actual
from app import crud

router = APIRouter(prefix="/tipos-servicio-recursos", tags=["tipos-servicio-recursos"])

# GET /tipos-servicio-recursos?tipo_servicio_id=...
@router.get("/", response_model=List[TipoServicioRecursoRead])
def listar_requerimientos(
    tipo_servicio_id: UUID,
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual)
):
    # Validar que el tipo de servicio pertenece a la empresa
    tipo_servicio = crud.crud_servicio.get(db, tipo_servicio_id)
    if tipo_servicio is None or tipo_servicio.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="Tipo de servicio no encontrado")
    
    return crud.crud_tipo_servicio_recurso.get_by_servicio(db, tipo_servicio_id)

# POST /tipos-servicio-recursos
@router.post("/", response_model=TipoServicioRecursoRead)
def crear_requerimiento(
    req_in: TipoServicioRecursoCreate,
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual)
):
    # Validar que el tipo de servicio pertenece a la empresa
    tipo_servicio = crud.crud_servicio.get(db, req_in.tipo_servicio_id)
    if tipo_servicio is None or tipo_servicio.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="Tipo de servicio no encontrado")
    
    return crud.crud_tipo_servicio_recurso.create(db, obj_in=req_in)

# GET /tipos-servicio-recursos/{requerimiento_id}
@router.get("/{requerimiento_id}", response_model=TipoServicioRecursoRead)
def obtener_requerimiento(
    requerimiento_id: UUID,
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual)
):
    requerimiento = crud.crud_tipo_servicio_recurso.get(db, requerimiento_id)
    if requerimiento is None:
        raise HTTPException(status_code=404, detail="Requerimiento no encontrado")

    tipo_servicio = crud.crud_servicio.get(db, requerimiento.tipo_servicio_id)
    if tipo_servicio is None or tipo_servicio.empresa_id != empresa.id:
        raise HTTPException(status_code=403, detail="Acceso no autorizado")
    
    return requerimiento

# PUT /tipos-servicio-recursos/{requerimiento_id}
@router.put("/{requerimiento_id}", response_model=TipoServicioRecursoRead)
def actualizar_requerimiento(
    requerimiento_id: UUID,
    req_in: TipoServicioRecursoUpdate,
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual)
):
    requerimiento = crud.crud_tipo_servicio_recurso.get(db, requerimiento_id)
    if requerimiento is None:
        raise HTTPException(status_code=404, detail="Requerimiento no encontrado")
    
    tipo_servicio = crud.crud_servicio.get(db, requerimiento.tipo_servicio_id)
    if tipo_servicio is None or tipo_servicio.empresa_id != empresa.id:
        raise HTTPException(status_code=403, detail="Acceso no autorizado")
    
    return crud.crud_tipo_servicio_recurso.update(db, db_obj=requerimiento, obj_in=req_in)

# DELETE /tipos-servicio-recursos/{requerimiento_id}
@router.delete("/{requerimiento_id}")
def eliminar_requerimiento(
    requerimiento_id: UUID,
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual)
):
    requerimiento = crud.crud_tipo_servicio_recurso.get(db, requerimiento_id)
    if requerimiento is None:
        raise HTTPException(status_code=404, detail="Requerimiento no encontrado")

    tipo_servicio = crud.crud_servicio.get(db, requerimiento.tipo_servicio_id)
    if tipo_servicio is None or tipo_servicio.empresa_id != empresa.id:
        raise HTTPException(status_code=403, detail="Acceso no autorizado")

    crud.crud_tipo_servicio_recurso.remove(db, id=requerimiento_id)
    return {"detail": "Requerimiento eliminado"}
