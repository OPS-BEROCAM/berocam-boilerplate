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
from app.utils.datetime_tz import convert_datetimes

from app.core.enums.prompt_patterns import (
    PatronEnum,
    AgenteEnum,
    BloqueEnum,
    PATRON_AGENTES,
    AGENTE_BLOQUES,
)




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
    - Para cualquier otra empresa:
      - Puede editar 'platform_admin'.
      - O un admin cuya empresa coincida con empresa_id.
    """
    from app.core.security import is_admin, is_platform_admin

    user_empresa_id: UUID | None = getattr(current_user, "empresa_id", None)
    nestor_id = SettingsFromDB.get_nestor_empresa_id(db)

    is_platform = is_platform_admin(current_user, db)
    is_admin_user = is_admin(current_user, db)

    # Caso Nestor: solo platform_admin
    if empresa_id == nestor_id:
        if not is_platform:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Solo un administrador de plataforma puede editar los prompts base (Nestor).",
            )
        return

    # Admin de plataforma siempre puede
    if is_platform:
        return

    # Empresa normal → solo admins de su propia empresa
    if empresa_id is not None and empresa_id != user_empresa_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No puedes editar prompts de otra empresa.",
        )

    if not is_admin_user:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No tienes permisos para editar prompts.",
        )


# ============================================================
# Helper de construcción de queries
# ============================================================

def _build_query(
    empresa_id: Optional[UUID],
    kind: Optional[str],
    agent: Optional[str],
    pattern: Optional[str],
    procedimiento: Optional[str],
    locale: Optional[str],
    is_active: Optional[bool],
    is_approved: Optional[bool],
    content_query: Optional[str],
    limit: int,
    offset: int,
) -> PromptBlockQuery:
    return PromptBlockQuery(
        empresa_id=empresa_id,
        kind=kind,
        agent=agent,
        pattern=pattern,
        procedimiento=procedimiento,
        locale=locale,
        is_active=is_active,
        is_approved=is_approved,
        content_query=content_query,
        limit=limit,
        offset=offset,
    )


def _resolve_tz(db: Session, empresa_id: Optional[UUID], current_user=None) -> str:
    if empresa_id:
        return SettingsFromDB.get_empresa_timezone(db, empresa_id)
    try:
        if current_user and getattr(current_user, "empresa_id", None):
            return SettingsFromDB.get_empresa_timezone(db, current_user.empresa_id)
    except Exception:
        pass
    return "UTC"


# ============================================================
# Configuración de patrones / agentes / bloques
# ============================================================

@router.get(
    "/config/patterns",
    summary="Devuelve la configuración de patrones, agentes y bloques",
)
def get_pattern_configuration():
    return {
        "patrones": [p.value for p in PatronEnum],
        "agentes": [a.value for a in AgenteEnum],
        "bloques": [b.value for b in BloqueEnum],
        "relaciones": {
            "patron_agentes": {
                patron.value: [agente.value for agente in agentes]
                for patron, agentes in PATRON_AGENTES.items()
            },
            "agente_bloques": {
                agente.value: [bloque.value for bloque in bloques]
                for agente, bloques in AGENTE_BLOQUES.items()
            },
        },
    }


# ============================================================
# CRUD básico
# ============================================================

@router.get("/", response_model=List[PromptBlockOut])
def list_prompt_blocks(
    empresa_id: Optional[UUID] = Query(None),
    kind: Optional[str] = Query(None),
    agent: Optional[str] = Query(None),
    pattern: Optional[str] = Query(None),
    procedimiento: Optional[str] = Query(None),
    locale: Optional[str] = Query(None),
    content_query: Optional[str] = Query(None),
    is_active: Optional[bool] = Query(None),
    is_approved: Optional[bool] = Query(None),
    limit: int = Query(100, gt=0, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    """
    Lista prompt_blocks usando el filtro PromptBlockQuery.
    """
    q = PromptBlockQuery(
        empresa_id=empresa_id,
        kind=kind,
        agent=agent,
        pattern=pattern,
        procedimiento=procedimiento,
        locale=locale,
        is_active=is_active,
        is_approved=is_approved,
        content_query=content_query,
        limit=limit,
        offset=offset,
    )
    items, _total = crud_prompt_block.list(db, q=q)
    tz = _resolve_tz(db, empresa_id, None)
    return convert_datetimes(items, tz)


@router.get(
    "/nestor",
    response_model=List[PromptBlockOut],
    summary="Lista PromptBlocks de Nestor (helper backend, empresa fija)",
)
def list_nestor_prompt_blocks(
    kind: Optional[str] = Query(None),
    agent: Optional[str] = Query(None),
    pattern: Optional[str] = Query(None),
    procedimiento: Optional[str] = Query(None),
    locale: Optional[str] = Query(None),
    content_query: Optional[str] = Query(None),
    is_active: Optional[bool] = Query(None),
    is_approved: Optional[bool] = Query(None),
    limit: int = Query(100, gt=0, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    Igual que list_prompt_blocks pero fijando empresa_id=Nestor
    sin exponer el UUID a la cuenta/usuario.
    """
    nestor_id = SettingsFromDB.get_nestor_empresa_id(db)
    ensure_can_edit_empresa(nestor_id, current_user, db)

    q = _build_query(
        empresa_id=nestor_id,
        kind=kind,
        agent=agent,
        pattern=pattern,
        procedimiento=procedimiento,
        locale=locale,
        is_active=is_active,
        is_approved=is_approved,
        content_query=content_query,
        limit=limit,
        offset=offset,
    )
    items, _total = crud_prompt_block.list(db, q=q)
    tz = _resolve_tz(db, nestor_id, current_user)
    return convert_datetimes(items, tz)


@router.get("/count", response_model=int)
def count_prompt_blocks(
    empresa_id: Optional[UUID] = Query(None),
    kind: Optional[str] = Query(None),
    agent: Optional[str] = Query(None),
    pattern: Optional[str] = Query(None),
    procedimiento: Optional[str] = Query(None),
    locale: Optional[str] = Query(None),
    content_query: Optional[str] = Query(None),
    is_active: Optional[bool] = Query(None),
    is_approved: Optional[bool] = Query(None),
    db: Session = Depends(get_db),
):
    """
    Devuelve el total de prompt_blocks que cumplen el filtro.
    """
    q = _build_query(
        empresa_id=empresa_id,
        kind=kind,
        agent=agent,
        pattern=pattern,
        procedimiento=procedimiento,
        locale=locale,
        is_active=is_active,
        is_approved=is_approved,
        content_query=content_query,
        limit=1,
        offset=0,
    )
    _items, total = crud_prompt_block.list(db, q=q)
    return total


@router.get(
    "/versions",
    response_model=List[PromptBlockOut],
    summary="Lista todas las versiones para empresa+pattern+agent+kind",
)
def list_prompt_block_versions(
    empresa_id: UUID = Query(...),
    kind: str = Query(...),
    agent: Optional[str] = Query(None),
    pattern: Optional[str] = Query("default"),
    procedimiento: Optional[str] = Query("default"),
    locale: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    ensure_can_edit_empresa(empresa_id, current_user, db)

    blocks = crud_prompt_block.get_all_versions_by_combo(
        db,
        empresa_id=empresa_id,
        kind=kind,
        agent=agent,
        pattern=pattern or "default",
        procedimiento=procedimiento or "default",
        locale=locale,
    )
    tz = _resolve_tz(db, empresa_id, current_user)
    return convert_datetimes(blocks, tz)


@router.get("/{id}", response_model=PromptBlockOut)
def get_prompt_block(
    id: UUID,
    db: Session = Depends(get_db),
):
    obj = crud_prompt_block.get(db, id=id)
    if not obj:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="PromptBlock no encontrado",
        )
    tz = _resolve_tz(db, obj.empresa_id, None)
    return convert_datetimes(obj, tz)


@router.post("/", response_model=PromptBlockOut, status_code=status.HTTP_201_CREATED)
def create_prompt_block(
    payload: PromptBlockCreate,
    deactivate_previous: bool = Query(
        True,
        description=(
            "Si el nuevo bloque está activo, desactiva anteriores del mismo "
            "(empresa_id, pattern, agent, kind)"
        ),
    ),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    Crea un nuevo PromptBlock aplicando la empresa del usuario si no viene en payload.
    """

    # 1) Resolver empresa_id del payload o user
    empresa_id_to_use: UUID | None = payload.empresa_id or getattr(
        current_user, "empresa_id", None
    )

    if empresa_id_to_use is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "No se pudo determinar la empresa para crear el PromptBlock. "
                "Indica empresa_id o asocia una empresa al usuario."
            ),
        )

    # 2) Permisos
    ensure_can_edit_empresa(empresa_id_to_use, current_user, db)

    # 3) Forzar empresa_id resuelta
    payload_with_empresa = payload.model_copy(update={"empresa_id": empresa_id_to_use})

    obj = crud_prompt_block.create(
        db,
        obj_in=payload_with_empresa,
        deactivate_previous=deactivate_previous,
    )
    tz = _resolve_tz(db, obj.empresa_id, current_user)
    return convert_datetimes(obj, tz)


@router.post(
    "/nestor",
    response_model=PromptBlockOut,
    status_code=status.HTTP_201_CREATED,
    summary="Crea PromptBlock en empresa Nestor (empresa fija)",
)
def create_nestor_prompt_block(
    payload: PromptBlockCreate,
    deactivate_previous: bool = Query(
        True,
        description=(
            "Si el nuevo bloque está activo, desactiva anteriores del mismo "
            "(pattern, agent, kind, locale) en Nestor"
        ),
    ),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    nestor_id = SettingsFromDB.get_nestor_empresa_id(db)
    ensure_can_edit_empresa(nestor_id, current_user, db)

    payload_with_empresa = payload.model_copy(update={"empresa_id": nestor_id})

    obj = crud_prompt_block.create(
        db,
        obj_in=payload_with_empresa,
        deactivate_previous=deactivate_previous,
    )
    tz = _resolve_tz(db, obj.empresa_id, current_user)
    return convert_datetimes(obj, tz)


@router.patch("/{id}", response_model=PromptBlockOut)
def update_prompt_block(
    id: UUID,
    payload: PromptBlockUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    db_obj = crud_prompt_block.get(db, id=id)
    if not db_obj:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="PromptBlock no encontrado",
        )

    ensure_can_edit_empresa(db_obj.empresa_id, current_user, db)

    obj = crud_prompt_block.update(db, db_obj=db_obj, obj_in=payload)
    tz = _resolve_tz(db, obj.empresa_id, current_user)
    return convert_datetimes(obj, tz)


@router.delete("/{id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_prompt_block(
    id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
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
# Versionado
# ============================================================

@router.post(
    "/{id}/new-version",
    response_model=PromptBlockOut,
    status_code=status.HTTP_201_CREATED,
)
def create_new_version_from_prompt(
    id: UUID,
    payload: PromptBlockNewVersionRequest,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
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
    tz = _resolve_tz(db, new_block.empresa_id, current_user)
    return convert_datetimes(new_block, tz)


@router.post(
    "/{id}/activate",
    response_model=PromptBlockOut,
)
def activate_prompt_version(
    id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    block = crud_prompt_block.get(db, id=id)
    if not block:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="PromptBlock no encontrado",
        )

    ensure_can_edit_empresa(block.empresa_id, current_user, db)

    activated = crud_prompt_block.activate_by_id(
        db,
        id=id,
    )
    if not activated:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="No se pudo activar la versión",
        )

    tz = _resolve_tz(db, activated.empresa_id, current_user)
    return convert_datetimes(activated, tz)


@router.post(
    "/activate-approved",
    response_model=List[PromptBlockOut],
)
def activate_approved_prompt_versions(
    empresa_id: Optional[UUID] = Query(
        None,
        description="Empresa a usar. Si se omite, se toma la del usuario autenticado.",
    ),
    agent: Optional[str] = Query(None),
    pattern: Optional[str] = Query(None),
    procedimiento: Optional[str] = Query(None),
    locale: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    empresa_id_to_use = empresa_id or getattr(current_user, "empresa_id", None)
    if empresa_id_to_use is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No se pudo determinar la empresa para activar las versiones aprobadas.",
        )

    ensure_can_edit_empresa(empresa_id_to_use, current_user, db)

    blocks = crud_prompt_block.activate_all_approved(
        db,
        empresa_id=empresa_id_to_use,
        agent=agent,
        pattern=pattern,
        procedimiento=procedimiento,
        locale=locale,
      
    )
    tz = _resolve_tz(db, empresa_id_to_use, current_user)
    return convert_datetimes(blocks, tz)


@router.post(
    "/nestor/activate-approved",
    response_model=List[PromptBlockOut],
    summary="Activa en bloque las versiones aprobadas de Nestor (empresa fija)",
)
def activate_approved_prompt_versions_nestor(
    agent: Optional[str] = Query(None),
    pattern: Optional[str] = Query(None),
    procedimiento: Optional[str] = Query(None),
    locale: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    nestor_id = SettingsFromDB.get_nestor_empresa_id(db)
    ensure_can_edit_empresa(nestor_id, current_user, db)

    blocks = crud_prompt_block.activate_all_approved(
        db,
        empresa_id=nestor_id,
        agent=agent,
        pattern=pattern,
        procedimiento=procedimiento,
        locale=locale,
    )
    tz = _resolve_tz(db, nestor_id, current_user)
    return convert_datetimes(blocks, tz)


# ============================================================
# Lookup
# ============================================================

@router.post("/lookup")
def lookup_prompt_blocks(
    req: PromptLookupRequest,
    db: Session = Depends(get_db),
):
    resp = build_lookup(db=db, req=req)
    tz = _resolve_tz(db, req.empresa_id, None)
    return convert_datetimes(resp, tz)
