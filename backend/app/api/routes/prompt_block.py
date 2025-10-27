# app/api/routes/prompt_block.py
from __future__ import annotations
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_db 
from app.crud import crud_prompt_block
from app.schemas import (
    PromptBlockCreate,
    PromptBlockUpdate,
    PromptBlockOut,
    PromptBlockQuery,
    PromptLookupRequest,  # si usas /lookup
)

router = APIRouter(prefix="/prompt-blocks", tags=["prompt-blocks"])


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
    q = _build_query(empresa_id, kind, locale, is_active, limit=1, offset=0)
    _items, total = crud_prompt_block.list(db, q=q)
    return total


@router.get("/{id}", response_model=PromptBlockOut)
def get_prompt_block(
    id: UUID,
    db: Session = Depends(get_db),
):
    obj = crud_prompt_block.get(db, id=id)
    if not obj:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="PromptBlock no encontrado")
    return obj


@router.post("/", response_model=PromptBlockOut, status_code=status.HTTP_201_CREATED)
def create_prompt_block(
    payload: PromptBlockCreate,
    deactivate_previous: bool = Query(
        True,
        description="Si el nuevo bloque está activo, desactiva anteriores del mismo (empresa_id, kind, locale)",
    ),
    db: Session = Depends(get_db),
):
    obj = crud_prompt_block.create(db, obj_in=payload, deactivate_previous=deactivate_previous)
    return obj


@router.patch("/{id}", response_model=PromptBlockOut)
def update_prompt_block(
    id: UUID,
    payload: PromptBlockUpdate,
    db: Session = Depends(get_db),
):
    db_obj = crud_prompt_block.get(db, id=id)
    if not db_obj:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="PromptBlock no encontrado")

    obj = crud_prompt_block.update(db, db_obj=db_obj, obj_in=payload)
    return obj


@router.delete("/{id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_prompt_block(
    id: UUID,
    db: Session = Depends(get_db),
):
    db_obj = crud_prompt_block.get(db, id=id)
    if not db_obj:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="PromptBlock no encontrado")

    crud_prompt_block.delete(db, db_obj=db_obj)
    return None


# ---- Opcional: ensamblado/lookup por slots (base → empresa, merge por kind) ----
from app.services.prompt_lookup import build_lookup
@router.post("/lookup")
def lookup_prompt_blocks(req: PromptLookupRequest, db: Session = Depends(get_db)):
     return build_lookup(db=db, req=req)
