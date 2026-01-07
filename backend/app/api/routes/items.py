import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_user
from app.models import Item, User
from app.schemas import ItemCreate, ItemPublic, ItemsPublic, ItemUpdate, Message
from app.core.security import is_admin
from app.core.settings_from_db import SettingsFromDB
from app.utils.datetime_tz import convert_datetimes

router = APIRouter(prefix="/items", tags=["items"])


@router.get("/", response_model=ItemsPublic)
def read_items(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    skip: int = 0,
    limit: int = 100,
) -> Any:
    if is_admin(current_user, db):
        count = db.scalar(select(func.count()).select_from(Item))
        items = db.scalars(select(Item).order_by(Item.id).offset(skip).limit(limit)).all()
    else:
        count = db.scalar(
            select(func.count()).select_from(Item).where(Item.owner_id == current_user.id)
        )
        items = db.scalars(
            select(Item)
            .where(Item.owner_id == current_user.id)
            .order_by(Item.id)
            .offset(skip)
            .limit(limit)
        ).all()

    return ItemsPublic(
        data=[
            ItemPublic.model_validate(
                convert_datetimes(item, SettingsFromDB.get_empresa_timezone(db, getattr(item, "empresa_id", None) or getattr(current_user, "empresa_id", None) or "UTC")),
                from_attributes=True,
            )
            for item in items
        ],
        count=count,
    )


@router.get("/{id}", response_model=ItemPublic)
def read_item(
    id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Any:
    item = db.get(Item, id)
    if not item:
        raise HTTPException(status_code=404, detail="Elemento no encontrado")
    if not is_admin(current_user, db) and item.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="No tienes permisos para acceder a este recurso")
    tz = SettingsFromDB.get_empresa_timezone(db, getattr(item, "empresa_id", None) or getattr(current_user, "empresa_id", None) or "UTC")
    return convert_datetimes(item, tz)


@router.post("/", response_model=ItemPublic)
def create_item(
    item_in: ItemCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Any:
    item = Item(**item_in.model_dump(), owner_id=current_user.id)
    db.add(item)
    db.commit()
    db.refresh(item)
    tz = SettingsFromDB.get_empresa_timezone(db, getattr(item, "empresa_id", None) or getattr(current_user, "empresa_id", None) or "UTC")
    return convert_datetimes(item, tz)


@router.put("/{id}", response_model=ItemPublic)
def update_item(
    id: uuid.UUID,
    item_in: ItemUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Any:
    item = db.get(Item, id)
    if not item:
        raise HTTPException(status_code=404, detail="Elemento no encontrado")
    if not is_admin(current_user, db) and item.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="No tienes permisos para modificar este recurso")

    for field, value in item_in.model_dump(exclude_unset=True).items():
        setattr(item, field, value)

    db.add(item)
    db.commit()
    db.refresh(item)
    tz = SettingsFromDB.get_empresa_timezone(db, getattr(item, "empresa_id", None) or getattr(current_user, "empresa_id", None) or "UTC")
    return convert_datetimes(item, tz)


@router.delete("/{id}", response_model=Message)
def delete_item(
    id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Message:
    item = db.get(Item, id)
    if not item:
        raise HTTPException(status_code=404, detail="Elemento no encontrado")
    if not is_admin(current_user, db) and item.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="No tienes permisos para eliminar este recurso")

    db.delete(item)
    db.commit()
    return Message(message="Elemento eliminado correctamente")
