from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.schemas.empresa import (
    EmpresaCreate,
    EmpresaOut,
    EmpresaUpdate,
    EmpresaFunctionsOut,
)
from app.crud.empresa import crud_empresa
from app.api.deps import get_db, get_current_user
from app.core.settings_from_db import SettingsFromDB
from app.core.enums.empresa_functions import compute_menu_entries_from_codes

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


@router.get("/dominio/{dominio_busqueda}/functions", response_model=EmpresaFunctionsOut)
def obtener_funciones_empresa_por_dominio(
    dominio_busqueda: str,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),  # fuerza autenticación
):
    """
    Devuelve la lista de códigos de función habilitados para una empresa,
    identificada por su dominio.
    """
    empresa = crud_empresa.get_by_dominio(db, dominio_busqueda)
    if not empresa:
        raise HTTPException(status_code=404, detail="Empresa no encontrada")


    # Tira de la caché de SettingsFromDB (solo funciones enabled + activas)
    function_codes = SettingsFromDB.get_empresa_function_codes(db, empresa.id)

    # Entradas de menú derivadas de esas funciones
    menu_entries = compute_menu_entries_from_codes(function_codes)
    
    return EmpresaFunctionsOut(
        empresa_id=empresa.id,
        function_codes=function_codes,
        menu_entries=menu_entries,
    )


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
            raise HTTPException(
                status_code=400,
                detail="El dominio ya está en uso por otra empresa",
            )

    updated = crud_empresa.update(db, empresa, empresa_in)
    # Invalidar caches relacionadas
    SettingsFromDB.invalidate_empresa_functions_cache(updated.id)
    SettingsFromDB.invalidate_empresa_timezone(updated.id)
    SettingsFromDB.invalidate_empresa_email_config(updated.id)
    return updated
