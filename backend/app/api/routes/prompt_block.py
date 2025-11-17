# app/api/routes/prompt_block.py
from __future__ import annotations

from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_user
from app.crud import crud_prompt_block
from app.schemas import (
    PromptBlockCreate,
    PromptBlockUpdate,
    PromptBlockOut,
    PromptBlockQuery,
    PromptLookupRequest,
    PromptBlockNewVersionRequest,
)
from app.core.settings_from_db import SettingsFromDB
from app.services.prompt_lookup import build_lookup


router = APIRouter(prefix="/prompt-blocks", tags=["prompt-blocks"])


# ============================================================
# Helpers de permisos
# ============================================================

def ensure_can_edit_empresa(
    empresa_id: UUID | None,
    current_user,
    db: Session,
) -> None:
    """
    Reglas de edición:
    - Si empresa_id corresponde a la empresa 'nestor' → sólo roles 'platform_admin'.
    - Si empresa normal:
      - Puede editar 'platform_admin' o admin de esa empresa (current_user.empresa_id).
    """
    user_roles = set(getattr(current_user, "roles", []) or [])
    user_empresa_id: UUID | None = getattr(current_user, "empresa_id", None)

    # Identificamos Nestor vía settings_from_db (slug = 'nestor')
    nestor_id = SettingsFromDB.get_nestor_empresa_id(db)

    # Nestor (capa base)
    if empresa_id == nestor_id:
        if "platform_admin" not in user_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Solo un administrador de plataforma puede editar los prompts base (Nestor).",
            )
        return

    # Empresa concreta → plataforma siempre puede
    if "platform_admin" in user_roles:
        return

    # Admin de su propia empresa
    if empresa_id is not None and empresa_id != user_empresa_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No puedes editar prompts de otra empresa.",
        )


# ============================================================
# Helper de construcción de queries
# ============================================================

def _build_query(
    empresa_id: Optional[UUID],
    kind: Optional[str],
    locale: Optional[str],
    is_active: Optional[bool],
    limit: int,
    offset: int,
) -> PromptBlockQuery:
    return PromptBlockQuery(
        empresa_id=empresa_id,
        kind=kind,
        locale=locale,
        is_active=is_active,
        limit=limit,
        offset=offset,
    )


# ============================================================
# CRUD básico
# ============================================================

@router.get("/", response_model=List[PromptBlockOut])
def list_prompt_blocks(
    empresa_id: Optional[UUID] = Query(None),
    kind: Optional[str] = Query(None, description="PBKind"),
    locale: Optional[str] = Query(None),
    is_active: Optional[bool] = Query(None),
    limit: int = Query(100, gt=0, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    """
    Lista prompt_blocks con filtros opcionales.

    Esta ruta es de lectura; no aplica restricciones de edición.
    (Si quieres endurecerla, se puede usar ensure_can_edit_empresa aquí
    filtrando por empresa_id y current_user).
    """
    q = _build_query(empresa_id, kind, locale, is_active, limit, offset)
    items, _total = crud_prompt_block.list(db, q=q)
    return items


@router.get("/count", response_model=int)
def count_prompt_blocks(
    empresa_id: Optional[UUID] = Query(None),
    kind: Optional[str] = Query(None, description="PBKind"),
    locale: Optional[str] = Query(None),
    is_active: Optional[bool] = Query(None),
    db: Session = Depends(get_db),
):
    """
    Devuelve el número total de prompt_blocks que cumplen el filtro.
    """
    q = _build_query(empresa_id, kind, locale, is_active, limit=1, offset=0)
    _items, total = crud_prompt_block.list(db, q=q)
    return total


@router.get("/{id}", response_model=PromptBlockOut)
def get_prompt_block(
    id: UUID,
    db: Session = Depends(get_db),
):
    """
    Obtiene un prompt_block por id.
    """
    obj = crud_prompt_block.get(db, id=id)
    if not obj:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="PromptBlock no encontrado",
        )
    return obj


@router.post("/", response_model=PromptBlockOut, status_code=status.HTTP_201_CREATED)
def create_prompt_block(
    payload: PromptBlockCreate,
    deactivate_previous: bool = Query(
        True,
        description=(
            "Si el nuevo bloque está activo, desactiva anteriores del mismo "
            "(empresa_id, kind, locale)"
        ),
    ),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    Crea un nuevo prompt_block.

    Si `deactivate_previous=True` y el nuevo bloque se marca como activo,
    desactiva las versiones previas de la misma combinación (empresa_id, kind, locale).
    """
    ensure_can_edit_empresa(payload.empresa_id, current_user, db)
    obj = crud_prompt_block.create(
        db,
        obj_in=payload,
        deactivate_previous=deactivate_previous,
    )
    return obj


@router.patch("/{id}", response_model=PromptBlockOut)
def update_prompt_block(
    id: UUID,
    payload: PromptBlockUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    Actualiza un prompt_block existente (sin crear nueva versión).

    Para cambios de comportamiento, se recomienda usar la ruta de nueva versión
    `/{id}/new-version` para mantener histórico.
    """
    db_obj = crud_prompt_block.get(db, id=id)
    if not db_obj:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="PromptBlock no encontrado",
        )

    ensure_can_edit_empresa(db_obj.empresa_id, current_user, db)

    obj = crud_prompt_block.update(db, db_obj=db_obj, obj_in=payload)
    return obj


@router.delete("/{id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_prompt_block(
    id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    Elimina un prompt_block.
    """
    db_obj = crud_prompt_block.get(db, id=id)
    if not db_obj:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="PromptBlock no encontrado",
        )

    ensure_can_edit_empresa(db_obj.empresa_id, current_user, db)

    crud_prompt_block.delete(db, db_obj=db_obj)
    return None


# ============================================================
# Versionado: historial / nueva versión / activar versión
# (requiere que el CRUD tenga get_all_versions_by_combo,
#  create_new_version_from_existing, activate_by_id)
# ============================================================

@router.get(
    "/versions",
    response_model=List[PromptBlockOut],
    summary="Lista todas las versiones para empresa+kind+locale",
)
def list_prompt_block_versions(
    empresa_id: UUID = Query(...),
    kind: str = Query(..., description="PBKind"),
    locale: str = Query(...),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    Devuelve todas las versiones (activas y desactivadas) para la combinación
    (empresa_id, kind, locale), ordenadas de más reciente a más antigua.

    Esta ruta está pensada para la pantalla de historial de versiones.
    """
    ensure_can_edit_empresa(empresa_id, current_user, db)

    blocks = crud_prompt_block.get_all_versions_by_combo(
        db,
        empresa_id=empresa_id,
        kind=kind,
        locale=locale,
    )
    return blocks


@router.post(
    "/{id}/new-version",
    response_model=PromptBlockOut,
    status_code=status.HTTP_201_CREATED,
    summary="Crea una nueva versión a partir de un prompt existente",
)
def create_new_version_from_prompt(
    id: UUID,
    payload: PromptBlockNewVersionRequest,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    Crea una nueva versión para la misma combinación (empresa_id, kind, locale)
    tomando como base el prompt con id = id.

    - La nueva versión siempre empieza desactivada.
    - Si `payload.activate=True`, se activa y se desactivan las demás versiones
      de esa combinación.
    """
    base_block = crud_prompt_block.get(db, id=id)
    if not base_block:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="PromptBlock base no encontrado",
        )

    ensure_can_edit_empresa(base_block.empresa_id, current_user, db)

    new_block = crud_prompt_block.create_new_version_from_existing(
        db,
        base_block=base_block,
        content=payload.content,
        version_name=payload.version_name,
        version_comment=payload.version_comment,
        activate=payload.activate,
    )
    return new_block


@router.post(
    "/{id}/activate",
    response_model=PromptBlockOut,
    summary="Activa una versión concreta y desactiva el resto de esa combinación",
)
def activate_prompt_version(
    id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    Activa la versión identificada por id y desactiva el resto de versiones
    (misma empresa_id, kind, locale).
    """
    block = crud_prompt_block.get(db, id=id)
    if not block:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="PromptBlock no encontrado",
        )

    ensure_can_edit_empresa(block.empresa_id, current_user, db)

    activated = crud_prompt_block.activate_by_id(db, id=id)
    if not activated:
        # En teoría no deberíamos llegar aquí si get() ha encontrado el registro
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="No se pudo activar la versión",
        )

    return activated


# ============================================================
# Lookup: ensamblado/merge de prompts (base → empresa, etc.)
# ============================================================

@router.post("/lookup")
def lookup_prompt_blocks(
    req: PromptLookupRequest,
    db: Session = Depends(get_db),
):
    """
    Punto de entrada para el ensamblado de prompts (lookup por slots/kind),
    delegando en el servicio `build_lookup`.
    """
    return build_lookup(db=db, req=req)
