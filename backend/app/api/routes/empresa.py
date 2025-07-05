# app/routers/empresa.py
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.schemas.empresa import EmpresaCreate, EmpresaOut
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
    