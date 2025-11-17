# app/crud/prompt_block.py
from __future__ import annotations

from typing import List, Optional, Tuple, Union
from uuid import UUID

from sqlalchemy.orm import Session
from sqlalchemy import func

from app.models.prompt_block import PromptBlock
from app.schemas.prompt_block import (
    PromptBlockCreate,
    PromptBlockUpdate,
    PromptBlockQuery,
)


# -------------------------------------------------------------------
# Utilidad interna: convertir Pydantic/dict a dict plano
# -------------------------------------------------------------------

def _to_data(obj_in: Union[PromptBlockCreate, PromptBlockUpdate, dict]) -> dict:
    """
    Normaliza un objeto de entrada (Pydantic v2 / v1 o dict) a dict plano,
    excluyendo campos no establecidos.
    """
    if isinstance(obj_in, dict):
        return obj_in

    # Pydantic v2
    if hasattr(obj_in, "model_dump"):
        return obj_in.model_dump(exclude_unset=True)

    # Pydantic v1 (por si acaso)
    if hasattr(obj_in, "dict"):
        return obj_in.dict(exclude_unset=True)

    raise TypeError(f"Tipo no soportado para obj_in: {type(obj_in)}")


# -------------------------------------------------------------------
# CRUD de PromptBlock (sin heredar de CRUDBase)
# -------------------------------------------------------------------

class PromptBlockCRUD:
    """
    CRUD específico para PromptBlock, incluyendo helpers de versionado.

    Convenciones:
    - Muchas versiones por combinación (empresa_id, kind, locale).
    - A lo sumo UNA versión activa por combinación (en BBDD lo garantiza
      el índice filtrado UX_prompt_block_active).
    - `version` es un número incremental interno.
    - `version_name` es un alias humano para mostrar en UI.
    - `version_comment` documenta los cambios.
    """

    model = PromptBlock

    # ============================================================
    # Métodos básicos
    # ============================================================

    def get(self, db: Session, *, id: UUID) -> Optional[PromptBlock]:
        return db.get(self.model, id)

    def list(
        self,
        db: Session,
        *,
        q: PromptBlockQuery,
    ) -> Tuple[List[PromptBlock], int]:
        """
        Lista PromptBlocks según el filtro PromptBlockQuery y devuelve:
        (items, total).
        """
        query = db.query(self.model)

        if q.empresa_id is not None:
            query = query.filter(self.model.empresa_id == q.empresa_id)
        if q.kind is not None:
            query = query.filter(self.model.kind == q.kind)
        if q.locale is not None:
            query = query.filter(self.model.locale == q.locale)
        if q.is_active is not None:
            query = query.filter(self.model.is_active == q.is_active)

        total = query.order_by(None).count()

        items = (
            query.order_by(self.model.updated_at.desc())
            .offset(q.offset)
            .limit(q.limit)
            .all()
        )

        return items, total

    def create(
        self,
        db: Session,
        *,
        obj_in: PromptBlockCreate,
        deactivate_previous: bool = True,
    ) -> PromptBlock:
        """
        Crea un nuevo PromptBlock.

        Si `deactivate_previous=True` y el nuevo bloque se marca como activo,
        desactiva las versiones previas de la misma combinación
        (empresa_id, kind, locale).
        """
        data = _to_data(obj_in)
        obj = self.model(**data)  # type: ignore[arg-type]
        db.add(obj)
        db.flush()  # para tener id y valores por defecto

        if deactivate_previous and obj.is_active:
            (
                db.query(self.model)
                .filter(
                    self.model.empresa_id == obj.empresa_id,
                    self.model.kind == obj.kind,
                    self.model.locale == obj.locale,
                    self.model.id != obj.id,
                )
                .update({"is_active": False}, synchronize_session=False)
            )

        db.commit()
        db.refresh(obj)
        return obj

    def update(
        self,
        db: Session,
        *,
        db_obj: PromptBlock,
        obj_in: PromptBlockUpdate,
    ) -> PromptBlock:
        """
        Actualiza un PromptBlock existente (sin cambiar versión numérica).
        Para cambios de comportamiento relevantes, es preferible crear
        una nueva versión.
        """
        data = _to_data(obj_in)

        for field, value in data.items():
            setattr(db_obj, field, value)

        db.add(db_obj)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    def delete(self, db: Session, *, db_obj: PromptBlock) -> None:
        db.delete(db_obj)
        db.commit()

    # ============================================================
    # Búsqueda por combinación & helpers de versión
    # ============================================================

    def get_active_by_combo(
        self,
        db: Session,
        *,
        empresa_id: UUID,
        kind: str,
        locale: str,
    ) -> Optional[PromptBlock]:
        """
        Devuelve la versión activa para (empresa_id, kind, locale), si existe.
        """
        return (
            db.query(self.model)
            .filter(
                self.model.empresa_id == empresa_id,
                self.model.kind == kind,
                self.model.locale == locale,
                self.model.is_active == True,
            )
            .order_by(self.model.version.desc())
            .first()
        )

    def get_all_versions_by_combo(
        self,
        db: Session,
        *,
        empresa_id: UUID,
        kind: str,
        locale: str,
    ) -> List[PromptBlock]:
        """
        Devuelve todas las versiones (activas y desactivadas) para la combinación
        (empresa_id, kind, locale), ordenadas de más reciente a más antigua.
        """
        return (
            db.query(self.model)
            .filter(
                self.model.empresa_id == empresa_id,
                self.model.kind == kind,
                self.model.locale == locale,
            )
            .order_by(self.model.version.desc(), self.model.updated_at.desc())
            .all()
        )

    def get_by_combo_and_version(
        self,
        db: Session,
        *,
        empresa_id: UUID,
        kind: str,
        locale: str,
        version: int,
    ) -> Optional[PromptBlock]:
        """
        Devuelve una versión concreta para (empresa_id, kind, locale, version),
        o None si no existe.
        """
        return (
            db.query(self.model)
            .filter(
                self.model.empresa_id == empresa_id,
                self.model.kind == kind,
                self.model.locale == locale,
                self.model.version == version,
            )
            .first()
        )

    def compute_next_version_for_combo(
        self,
        db: Session,
        *,
        empresa_id: UUID,
        kind: str,
        locale: str,
    ) -> int:
        """
        Calcula el siguiente número de versión para la combinación dada.
        """
        max_version = (
            db.query(func.max(self.model.version))
            .filter(
                self.model.empresa_id == empresa_id,
                self.model.kind == kind,
                self.model.locale == locale,
            )
            .scalar()
            or 0
        )
        return max_version + 1

    def create_new_version_from_existing(
        self,
        db: Session,
        *,
        base_block: PromptBlock,
        content: str,
        version_name: Optional[str],
        version_comment: Optional[str],
        activate: bool = False,
    ) -> PromptBlock:
        """
        Crea una nueva versión para la MISMA combinación (empresa_id, kind, locale)
        a partir de un bloque existente.

        - Calcula version = max(existing) + 1.
        - Crea la nueva versión inicialmente desactivada.
        - Si activate=True, activa la nueva versión y desactiva el resto.
        """
        new_version = self.compute_next_version_for_combo(
            db,
            empresa_id=base_block.empresa_id,
            kind=base_block.kind,
            locale=base_block.locale,
        )

        new_block = self.model(
            empresa_id=base_block.empresa_id,
            kind=base_block.kind,
            locale=base_block.locale,
            version=new_version,
            is_active=False,  # siempre empieza desactivada
            content=content,
            version_name=version_name,
            version_comment=version_comment,
        )
        db.add(new_block)
        db.flush()  # para obtener id

        if activate:
            # Activa esta versión nueva y desactiva el resto
            self._activate_instance(db, prompt_block=new_block, commit=False)

        db.commit()
        db.refresh(new_block)
        return new_block

    def _activate_instance(
        self,
        db: Session,
        *,
        prompt_block: PromptBlock,
        commit: bool = True,
    ) -> PromptBlock:
        """
        Implementación interna: activa una instancia concreta y desactiva
        las demás de su combinación (empresa_id, kind, locale).
        """
        (
            db.query(self.model)
            .filter(
                self.model.empresa_id == prompt_block.empresa_id,
                self.model.kind == prompt_block.kind,
                self.model.locale == prompt_block.locale,
                self.model.id != prompt_block.id,
            )
            .update({"is_active": False}, synchronize_session=False)
        )

        prompt_block.is_active = True

        if commit:
            db.commit()
            db.refresh(prompt_block)

        return prompt_block

    def activate_by_id(
        self,
        db: Session,
        *,
        id: UUID,
    ) -> Optional[PromptBlock]:
        """
        Activa la versión identificada por id y desactiva el resto de esa
        combinación. Devuelve el bloque activado o None si no existe.
        """
        block: Optional[PromptBlock] = self.get(db, id=id)
        if not block:
            return None

        return self._activate_instance(db, prompt_block=block, commit=True)


crud_prompt_block = PromptBlockCRUD()

