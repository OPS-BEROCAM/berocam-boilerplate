from __future__ import annotations

from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_user
from app.crud.llm_function import crud_llm_function
from app.schemas.llm_function import (
    LlmFunctionCreate,
    LlmFunctionUpdate,
    LlmFunctionOut,
)
from app.utils.datetime_tz import convert_datetimes

router = APIRouter(prefix="/llm-functions", tags=["llm-functions"])


def ensure_is_platform_admin(current_user) -> None:
    """
    Helper simple: asegura que el usuario es admin de plataforma.

    Ajusta esta función a tu modelo real de permisos, por ejemplo:
    - current_user.roles contiene 'platform_admin'
    """
    r = getattr(current_user, "role", None)
    role = {r} if r else set()
    if role == "admin" :
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Solo un administrador de plataforma puede gestionar el catálogo de funciones.",
        )


@router.get("/", response_model=List[LlmFunctionOut])
def list_llm_functions(
    search: Optional[str] = Query(
        None,
        description="Búsqueda textual por code/name/description",
    ),
    category: Optional[str] = Query(
        None,
        description="Filtra por categoría de función",
    ),
    is_active: Optional[bool] = Query(
        None,
        description="Filtra por funciones activas/inactivas",
    ),
    limit: int = Query(100, gt=0, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    Lista el catálogo global de funciones (llm_function) con filtros básicos.

    Solo accesible para plataforma (no atado a una empresa concreta).
    """
    ensure_is_platform_admin(current_user)

    items, _total = crud_llm_function.list(
        db,
        search=search,
        category=category,
        is_active=is_active,
        limit=limit,
        offset=offset,
    )
    return convert_datetimes(items, "UTC")


@router.get("/{id}", response_model=LlmFunctionOut)
def get_llm_function(
    id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    Devuelve una función por id.
    """
    ensure_is_platform_admin(current_user)

    obj = crud_llm_function.get(db, id=id)
    if not obj:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Función no encontrada",
        )
    return convert_datetimes(obj, "UTC")


@router.post(
    "/",
    response_model=LlmFunctionOut,
    status_code=status.HTTP_201_CREATED,
)
def create_llm_function(
    payload: LlmFunctionCreate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    Crea una nueva función global.

    - `code` debe ser único (ej. 'calendar', 'orders').
    - `name`, `description`, `category` describen la función a nivel negocio.
    """
    ensure_is_platform_admin(current_user)

    # Opcional: evitar duplicados por code a nivel de lógica antes de que salte el constraint
    existing = crud_llm_function.get_by_code(db, code=payload.code)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Ya existe una función con el código '{payload.code}'.",
        )

    obj = crud_llm_function.create(db, obj_in=payload)
    return convert_datetimes(obj, "UTC")


@router.patch("/{id}", response_model=LlmFunctionOut)
def update_llm_function(
    id: UUID,
    payload: LlmFunctionUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    Actualiza una función existente (nombre, descripción, categoría, is_active).
    No permite cambiar el `code` desde esta ruta.
    """
    ensure_is_platform_admin(current_user)

    db_obj = crud_llm_function.get(db, id=id)
    if not db_obj:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Función no encontrada",
        )

    obj = crud_llm_function.update(db, db_obj=db_obj, obj_in=payload)
    return convert_datetimes(obj, "UTC")


@router.delete("/{id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_llm_function(
    id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    Elimina una función del catálogo global.

    Ten en cuenta:
    - Si hay relaciones en empresa_function, con ON DELETE CASCADE se eliminarán.
    - Alternativamente puedes usar `is_active=False` en lugar de borrar.
    """
    ensure_is_platform_admin(current_user)

    db_obj = crud_llm_function.get(db, id=id)
    if not db_obj:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Función no encontrada",
        )

    crud_llm_function.delete(db, db_obj=db_obj)
    return None
