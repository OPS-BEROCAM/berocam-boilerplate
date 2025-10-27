# app/crud/prompt_block.py
from __future__ import annotations
from typing import List, Optional, Tuple
from uuid import UUID

from sqlalchemy import select, update, and_, func, literal
from sqlalchemy.orm import Session

from app.models import PromptBlock  # SQLAlchemy ORM model (tabla prompt_block)
from app.schemas import (
    PromptBlockCreate,
    PromptBlockUpdate,
    PromptBlockOut,
    PromptBlockQuery,
)


class CRUDPromptBlock:
    """
    CRUD para PromptBlock con utilidades de negocio:
    - create(): si is_active=True, desactiva los anteriores de (empresa_id, kind, locale)
    - list(): filtrado por empresa/kind/locale/is_active + paginación
    """

    # ------- Básicos -------

    def get(self, db: Session, *, id: UUID) -> Optional[PromptBlock]:
        return db.get(PromptBlock, id)

    def list(
        self,
        db: Session,
        *,
        q: PromptBlockQuery,
    ) -> Tuple[List[PromptBlock], int]:
        """
        Devuelve (items, total). Paginación con offset/limit.
        """
        stmt = select(PromptBlock)
        where = []

        if q.empresa_id is not None:
            where.append(PromptBlock.empresa_id == q.empresa_id)
        if q.kind is not None:
            where.append(PromptBlock.kind == q.kind)
        if q.locale is not None:
            where.append(PromptBlock.locale == q.locale)
        if q.is_active is not None:
            where.append(PromptBlock.is_active == q.is_active)

        if where:
            stmt = stmt.where(and_(*where))

        # Orden útil por defecto: más recientes primero, y versión más alta
        stmt = stmt.order_by(PromptBlock.created_at.desc(), PromptBlock.version.desc())

        # Total
        total_stmt = select(func.count(literal(1))).select_from(PromptBlock)
        if where:
            total_stmt = total_stmt.where(and_(*where))
        total = db.execute(total_stmt).scalar_one()

        # Page
        items = db.execute(stmt.offset(q.offset).limit(q.limit)).scalars().all()
        return items, total

    def create(
        self,
        db: Session,
        *,
        obj_in: PromptBlockCreate,
        deactivate_previous: bool = True,
    ) -> PromptBlock:
        if obj_in.is_active and deactivate_previous:
            upd = (
                update(PromptBlock)
                .where(
                    (PromptBlock.empresa_id.is_(None) if obj_in.empresa_id is None
                    else PromptBlock.empresa_id == obj_in.empresa_id),
                    PromptBlock.kind == obj_in.kind,
                    (PromptBlock.locale.is_(None) if obj_in.locale is None
                    else PromptBlock.locale == obj_in.locale),
                    PromptBlock.is_active == True,   # <- clave para SQL Server (BIT)
                )
                .values(is_active=False)
            )
            db.execute(upd)

        db_obj = PromptBlock(
            empresa_id=obj_in.empresa_id,
            kind=obj_in.kind,
            locale=obj_in.locale,
            version=obj_in.version,
            is_active=obj_in.is_active,
            content=obj_in.content,
        )
        db.add(db_obj)
        db.commit()
        db.refresh(db_obj)
        return db_obj
    

    def update(
        self,
        db,
        *,
        db_obj: PromptBlock,
        obj_in: PromptBlockUpdate,
        deactivate_previous_on_active: bool = True,
    ) -> PromptBlock:
        data = obj_in.model_dump(exclude_unset=True)

        # Mejor: mirar el valor literal, no bool()
        activating = (data.get("is_active") is True)

        for field, value in data.items():
            setattr(db_obj, field, value)

        db.add(db_obj)
        db.commit()
        db.refresh(db_obj)

        if activating and deactivate_previous_on_active:
            upd = (
                update(PromptBlock)
                .where(
                    PromptBlock.id != db_obj.id,
                    PromptBlock.kind == db_obj.kind,
                    (PromptBlock.empresa_id.is_(None) if db_obj.empresa_id is None
                    else PromptBlock.empresa_id == db_obj.empresa_id),
                    (PromptBlock.locale.is_(None) if db_obj.locale is None
                    else PromptBlock.locale == db_obj.locale),
                    
                    PromptBlock.is_active == True,
                )
                .values(is_active=False)
            )
            db.execute(upd)
            db.commit()

        return db_obj

    def delete(self, db: Session, *, db_obj: PromptBlock) -> None:
        """
        Borrado físico. Si prefieres soft-delete, añade columna y cámbialo.
        """
        db.delete(db_obj)
        db.commit()


crud_prompt_block = CRUDPromptBlock()
