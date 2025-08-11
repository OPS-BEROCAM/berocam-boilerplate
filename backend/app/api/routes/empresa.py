from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.schemas.empresa import EmpresaCreate, EmpresaOut,EmpresaUpdate
from app.crud.empresa  import crud_empresa
from app.api.deps import get_db, get_current_user

router = APIRouter(prefix="/empresas", tags=["empresas"])

@router.post("/", response_model=EmpresaOut)
def crear_empresa(
    empresa_in: EmpresaCreate,
    db: Session = Depends(get_db),
):
    existente = crud_empresa.get_by_dominio(db, empresa_in.dominio)
    if existente:
        raise HTTPException(status_code=400, detail="El dominio ya está registrado")
    
    return crud_empresa.create(db, empresa_in)

@router.get("/dominio/{dominio_busqueda}", response_model=EmpresaOut)
def obtener_empresa_por_dominio(
    dominio_busqueda: str,
    db: Session = Depends(get_db),
):
    empresa = crud_empresa.get_by_dominio(db, dominio_busqueda)
    if not empresa:
        raise HTTPException(status_code=404, detail="Empresa no encontrada")
    return empresa


@router.put("/{empresa_id}", response_model=EmpresaOut)
def actualizar_empresa(
    empresa_id: UUID,
    empresa_in: EmpresaUpdate,
    db: Session = Depends(get_db),
):
    empresa = crud_empresa.get_by_id(db, empresa_id)
    if not empresa:
        raise HTTPException(status_code=404, detail="Empresa no encontrada")

    # Validar que el nuevo dominio (si cambia) no esté ya en uso por otra empresa
    if empresa_in.dominio and empresa_in.dominio != empresa.dominio:
        existente = crud_empresa.get_by_dominio(db, empresa_in.dominio)
        if existente and existente.id != empresa_id:
            raise HTTPException(status_code=400, detail="El dominio ya está en uso por otra empresa")

    return crud_empresa.update(db, empresa, empresa_in)

