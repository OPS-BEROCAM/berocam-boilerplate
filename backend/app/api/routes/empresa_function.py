from __future__ import annotations

from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_user
from app.crud.llm_function import crud_llm_function
from app.crud.empresa_function import crud_empresa_function
from app.schemas.empresa_function import (
    EmpresaFunctionCreate,
    EmpresaFunctionOut,
)
from app.core.settings_from_db import SettingsFromDB
from app.utils.datetime_tz import convert_datetimes

router = APIRouter(prefix="/empresa-functions", tags=["empresa-functions"])


def ensure_can_edit_empresa(
    empresa_id: UUID,
    current_user,
    db: Session,
) -> None:
    """
    Reglas de edición para configuración por empresa:

    - Si empresa_id corresponde a Nestor/base → solo 'platform_admin'.
    - En empresa normal:
      - 'platform_admin' siempre puede.
      - Admin de esa empresa también puede.

    Ajusta la lógica a tu modelo real.
    """
    user_roles = set(getattr(current_user, "roles", []) or [])
    user_empresa_id: UUID | None = getattr(current_user, "empresa_id", None)

    nestor_id = SettingsFromDB.get_nestor_empresa_id(db)

    if empresa_id == nestor_id:
        if "platform_admin" not in user_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Solo un administrador de plataforma puede editar la configuración base (Nestor).",
            )
        return

    if "platform_admin" in user_roles:
        return

    if empresa_id != user_empresa_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No puedes editar la configuración de otra empresa.",
        )


@router.get("/", response_model=List[EmpresaFunctionOut])
def list_empresa_functions(
    empresa_id: UUID = Query(...),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    Lista todas las funciones asociadas a una empresa (habilitadas o no).

    Útil para pintar la tabla de checkboxes de funciones en la UI:
    - luego cruzas con el catálogo global (llm_function) para mostrar code/name.
    """
    ensure_can_edit_empresa(empresa_id, current_user, db)

    items = crud_empresa_function.list_for_empresa(db, empresa_id=empresa_id)
    tz = SettingsFromDB.get_empresa_timezone(db, empresa_id)
    return convert_datetimes(items, tz)


@router.post(
    "/",
    response_model=EmpresaFunctionOut,
    status_code=status.HTTP_201_CREATED,
)
def upsert_empresa_function(
    payload: EmpresaFunctionCreate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    Alta o actualización de la habilitación de una función para una empresa.

    - Si empresa+function no existe → crea la entrada.
    - Si ya existe → actualiza `is_enabled`.

    Esto está pensado para hacer toggles desde la UI (checkboxes).
    """
    ensure_can_edit_empresa(payload.empresa_id, current_user, db)

    # Validamos que la función exista en el catálogo global
    func = crud_llm_function.get(db, id=payload.function_id)
    if not func:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La función indicada no existe en el catálogo global.",
        )

    obj = crud_empresa_function.upsert(db, obj_in=payload)

    # invalidamos la caché de funciones de esa empresa
    # para que SettingsFromDB.get_empresa_function_codes(...) se recalcule.
    SettingsFromDB.invalidate_empresa_functions_cache(payload.empresa_id)

    tz = SettingsFromDB.get_empresa_timezone(db, payload.empresa_id)
    return convert_datetimes(obj, tz)


@router.delete(
    "/",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_empresa_function(
    empresa_id: UUID = Query(...),
    function_id: UUID = Query(...),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    Elimina la relación empresa-función por completo.

    En la práctica, muchas veces basta con marcar is_enabled = False con
    el endpoint de upsert, pero este delete permite “limpiar” relaciones
    si quieres que desaparezcan.
    """
    ensure_can_edit_empresa(empresa_id, current_user, db)

    crud_empresa_function.delete(
        db,
        empresa_id=empresa_id,
        function_id=function_id,
    )

    # Igual que en el upsert: si borramos la relación, la caché queda obsoleta.
    SettingsFromDB.invalidate_empresa_functions_cache(empresa_id)

    return None
