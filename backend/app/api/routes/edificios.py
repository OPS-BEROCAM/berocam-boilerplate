# app/api/routes/edificios.py
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from uuid import UUID
from typing import List

from app.api.deps import get_db, get_empresa_actual
from app.models.empresa import Empresa
from app.schemas.edificio import EdificioCreate, EdificioUpdate, EdificioRead
from app import crud

router = APIRouter(prefix="/edificios", tags=["edificios"])


@router.get("/", response_model=List[EdificioRead])
def listar_edificios(
    db: Session = Depends(get_db),
    empresa: Empresa = Depends(get_empresa_actual),
):
    return crud.crud_edificio.get_by_empresa(db, empresa.id)


@router.post("/", response_model=EdificioRead, status_code=status.HTTP_201_CREATED)
def crear_edificio(
    edificio_in: EdificioCreate,
    db: Session = Depends(get_db),
    empresa: Empresa = Depends(get_empresa_actual),
):
    return crud.crud_edificio.create(db, empresa_id=empresa.id, obj_in=edificio_in)


@router.get("/{edificio_id}", response_model=EdificioRead)
def obtener_edificio(
    edificio_id: UUID,
    db: Session = Depends(get_db),
    empresa: Empresa = Depends(get_empresa_actual),
):
    edificio = crud.crud_edificio.get(db, edificio_id, empresa.id)
    if not edificio:
        raise HTTPException(status_code=404, detail="Edificio no encontrado")
    return edificio


@router.put("/{edificio_id}", response_model=EdificioRead)
def actualizar_edificio(
    edificio_id: UUID,
    edificio_in: EdificioUpdate,
    db: Session = Depends(get_db),
    empresa: Empresa = Depends(get_empresa_actual),
):
    edificio = crud.crud_edificio.get(db, edificio_id, empresa.id)
    if not edificio:
        raise HTTPException(status_code=404, detail="Edificio no encontrado")
    return crud.crud_edificio.update(db, edificio, edificio_in)


@router.delete("/{edificio_id}", status_code=status.HTTP_204_NO_CONTENT)
def borrar_edificio(
    edificio_id: UUID,
    db: Session = Depends(get_db),
    empresa: Empresa = Depends(get_empresa_actual),
):
    edificio = crud.crud_edificio.remove(db, edificio_id, empresa.id)
    if not edificio:
        raise HTTPException(status_code=404, detail="Edificio no encontrado")
    return None
