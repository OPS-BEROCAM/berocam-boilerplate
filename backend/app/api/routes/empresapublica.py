
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.schemas.empresa import EmpresaPublicaRead
from app.crud.empresa  import crud_empresa
from app.api.deps import get_empresa_actual, get_db
from app.models.empresa import Empresa

router = APIRouter(prefix="/public", tags=["empresa-publica"])

@router.get("/empresa", response_model=EmpresaPublicaRead)
def get_empresa_publica(empresa: Empresa = Depends(get_empresa_actual)):
    
    return EmpresaPublicaRead.model_validate(empresa)   