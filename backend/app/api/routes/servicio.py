from fastapi import APIRouter, Depends, Path, HTTPException
from sqlalchemy.orm import Session
from uuid import UUID
from typing import List

from app.schemas.servicio import ServicioCreate, ServicioOut, ServicioUpdate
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