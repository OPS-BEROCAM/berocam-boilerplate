# app/crud/prompt_block.py
from __future__ import annotations

from typing import List, Optional, Tuple, Union
from uuid import UUID

from sqlalchemy.orm import Session
from sqlalchemy import func, and_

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
    - Muchas versiones por combinación (empresa_id, agent, kind, locale).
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

        NOTA: el orden por defecto está alineado con el uso en UI:
        - agent
        - kind
        - order_index
        - updated_at DESC
        """
        query = db.query(self.model)

        if q.empresa_id is not None:
            query = query.filter(self.model.empresa_id == q.empresa_id)

        if q.kind is not None:
            query = query.filter(self.model.kind == q.kind)

        if q.agent is not None:
            # agent normalizado en el schema ("" -> None)
            query = query.filter(self.model.agent == q.agent)

        if q.locale is not None:
            query = query.filter(self.model.locale == q.locale)

        if q.is_active is not None:
            # Importante: == en lugar de .is_(True) por compatibilidad con SQL Server
            query = query.filter(self.model.is_active == q.is_active)

        if q.is_approved is not None:
            query = query.filter(self.model.is_approved == q.is_approved)

        total = query.order_by(None).count()

        items = (
            query.order_by(
                self.model.agent,
                self.model.kind,
                self.model.order_index,
                self.model.updated_at.desc(),
            )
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
        desactiva las versiones previas activas de la misma combinación
        (empresa_id, agent, kind, locale).

        Todo se hace en la misma transacción (commit aquí).
        """
        data = _to_data(obj_in)
        obj = self.model(**data)  # type: ignore[arg-type]
        db.add(obj)
        db.flush()  # para tener id y valores por defecto

        if deactivate_previous and obj.is_active:
            query = db.query(self.model).filter(
                self.model.empresa_id == obj.empresa_id,
                self.model.kind == obj.kind,
                self.model.id != obj.id,
                self.model.is_active == True,  # noqa: E712
            )

            # Locale
            if obj.locale is None:
                query = query.filter(self.model.locale.is_(None))
            else:
                query = query.filter(self.model.locale == obj.locale)

            # Agent
            if obj.agent is None:
                query = query.filter(self.model.agent.is_(None))
            else:
                query = query.filter(self.model.agent == obj.agent)

            query.update({"is_active": False}, synchronize_session=False)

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

        Reglas adicionales:
        - Si obj_in.is_active == True, esta versión se convierte en la única
          activa para su combinación (empresa_id, agent, kind, locale), desactivando
          las demás.
        - Si obj_in.is_active == False, simplemente se desactiva este bloque.
        - Si obj_in.is_active no viene informado, no se toca el estado activo.
        """
        data = _to_data(obj_in)

        for field, value in data.items():
            setattr(db_obj, field, value)

        # Garantizar unicidad de versión activa si se marca explícitamente como activa
        if data.get("is_active") is True:
            query = db.query(self.model).filter(
                self.model.empresa_id == db_obj.empresa_id,
                self.model.kind == db_obj.kind,
                self.model.id != db_obj.id,
                self.model.is_active == True,  # noqa: E712
            )

            # Locale
            if db_obj.locale is None:
                query = query.filter(self.model.locale.is_(None))
            else:
                query = query.filter(self.model.locale == db_obj.locale)

            # Agent
            if db_obj.agent is None:
                query = query.filter(self.model.agent.is_(None))
            else:
                query = query.filter(self.model.agent == db_obj.agent)

            query.update({"is_active": False}, synchronize_session=False)
            db_obj.is_active = True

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
        locale: Optional[str],
        agent: Optional[str] = None,
    ) -> Optional[PromptBlock]:
        """
        Devuelve la versión activa para (empresa_id, agent, kind, locale), si existe.

        agent es opcional para mantener compatibilidad con código legacy:
        - agent = None → solo bloques con agent NULL.
        """
        query = db.query(self.model).filter(
            self.model.empresa_id == empresa_id,
            self.model.kind == kind,
            self.model.is_active == True,  # noqa: E712
        )

        # Locale
        if locale is None or locale == "":
            query = query.filter(self.model.locale.is_(None))
        else:
            query = query.filter(self.model.locale == locale)

        # Agent
        if agent is None or agent == "":
            query = query.filter(self.model.agent.is_(None))
        else:
            query = query.filter(self.model.agent == agent)

        return query.order_by(self.model.version.desc()).first()

    def get_all_versions_by_combo(
        self,
        db: Session,
        *,
        empresa_id: UUID,
        kind: str,
        locale: Optional[str],
        agent: Optional[str] = None,
    ) -> List[PromptBlock]:
        """
        Devuelve todas las versiones (activas y desactivadas) para la combinación
        (empresa_id, agent, kind, locale), ordenadas de más reciente a más antigua.

        - Si locale es None o "", se interpretan bloques con locale NULL.
        - Si agent es None o "", se interpretan bloques con agent NULL.
        """
        query = db.query(self.model).filter(
            self.model.empresa_id == empresa_id,
            self.model.kind == kind,
        )

        # Locale
        if locale is None or locale == "":
            query = query.filter(self.model.locale.is_(None))
        else:
            query = query.filter(self.model.locale == locale)

        # Agent
        if agent is None or agent == "":
            query = query.filter(self.model.agent.is_(None))
        else:
            query = query.filter(self.model.agent == agent)

        return (
            query.order_by(self.model.version.desc(), self.model.updated_at.desc())
            .all()
        )

    def get_by_combo_and_version(
        self,
        db: Session,
        *,
        empresa_id: UUID,
        kind: str,
        locale: Optional[str],
        version: int,
        agent: Optional[str] = None,
    ) -> Optional[PromptBlock]:
        """
        Devuelve una versión concreta para
        (empresa_id, agent, kind, locale, version), o None si no existe.
        """
        query = db.query(self.model).filter(
            self.model.empresa_id == empresa_id,
            self.model.kind == kind,
            self.model.version == version,
        )

        # Locale
        if locale is None or locale == "":
            query = query.filter(self.model.locale.is_(None))
        else:
            query = query.filter(self.model.locale == locale)

        # Agent
        if agent is None or agent == "":
            query = query.filter(self.model.agent.is_(None))
        else:
            query = query.filter(self.model.agent == agent)

        return query.first()

    def compute_next_version_for_combo(
        self,
        db: Session,
        *,
        empresa_id: UUID,
        kind: str,
        locale: Optional[str],
        agent: Optional[str] = None,
    ) -> int:
        """
        Calcula el siguiente número de versión para la combinación dada.
        """
        query = db.query(func.max(self.model.version)).filter(
            self.model.empresa_id == empresa_id,
            self.model.kind == kind,
        )

        # Locale
        if locale is None or locale == "":
            query = query.filter(self.model.locale.is_(None))
        else:
            query = query.filter(self.model.locale == locale)

        # Agent
        if agent is None or agent == "":
            query = query.filter(self.model.agent.is_(None))
        else:
            query = query.filter(self.model.agent == agent)

        max_version = query.scalar() or 0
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
        Crea una nueva versión para la MISMA combinación
        (empresa_id, agent, kind, locale) a partir de un bloque existente.

        - Calcula version = max(existing) + 1.
        - Crea la nueva versión inicialmente desactivada y no aprobada.
        - Si activate=True, activa la nueva versión y desactiva el resto.
        """
        new_version = self.compute_next_version_for_combo(
            db,
            empresa_id=base_block.empresa_id,
            kind=base_block.kind,
            locale=base_block.locale,
            agent=base_block.agent,
        )

        new_block = self.model(
            empresa_id=base_block.empresa_id,
            kind=base_block.kind,
            agent=base_block.agent,
            locale=base_block.locale,
            version=new_version,
            is_active=False,      # siempre empieza desactivada
            is_approved=False,    # y sin aprobar
            order_index=base_block.order_index,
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
        las demás de su combinación (empresa_id, agent, kind, locale).
        """
        query = db.query(self.model).filter(
            self.model.empresa_id == prompt_block.empresa_id,
            self.model.kind == prompt_block.kind,
            self.model.id != prompt_block.id,
            self.model.is_active == True,  # noqa: E712
        )

        # Locale
        if prompt_block.locale is None:
            query = query.filter(self.model.locale.is_(None))
        else:
            query = query.filter(self.model.locale == prompt_block.locale)

        # Agent
        if prompt_block.agent is None:
            query = query.filter(self.model.agent.is_(None))
        else:
            query = query.filter(self.model.agent == prompt_block.agent)

        query.update({"is_active": False}, synchronize_session=False)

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

    # ============================================================
    # Activación en bloque: "activar todo lo aprobado"
    # ============================================================

    def activate_all_approved_for_agent(
        self,
        db: Session,
        *,
        empresa_id: UUID,
        agent: Optional[str],
        locale: Optional[str] = None,
    ) -> List[PromptBlock]:
        """
        Activa en bloque las ÚLTIMAS versiones aprobadas (is_approved = 1)
        por combinación (kind, locale) para (empresa_id, agent).

        Reglas:
        - Para cada (kind, locale) se escoge la versión aprobada con mayor `version`.
        - Se desactivan todas las versiones de esa combinación (empresa_id, agent, kind, locale).
        - Se marcan como activas las elegidas.
        - Todo en una única transacción.
        """
        base_filters = [
            self.model.empresa_id == empresa_id,
        ]

        # Agent
        if agent is None or agent == "":
            base_filters.append(self.model.agent.is_(None))
        else:
            base_filters.append(self.model.agent == agent)

        # Locale
        if locale is None or locale == "":
            base_filters.append(self.model.locale.is_(None))
        else:
            base_filters.append(self.model.locale == locale)

        # Subquery: última versión aprobada por (kind, locale)
        sub = (
            db.query(
                self.model.kind.label("kind"),
                self.model.locale.label("locale"),
                func.max(self.model.version).label("max_version"),
            )
            .filter(
                and_(
                    *base_filters,
                    self.model.is_approved == True,  # noqa: E712
                )
            )
            .group_by(self.model.kind, self.model.locale)
            .subquery()
        )

        # Bloques a activar
        new_actives: List[PromptBlock] = (
            db.query(self.model)
            .join(
                sub,
                and_(
                    self.model.kind == sub.c.kind,
                    self.model.locale == sub.c.locale,
                    self.model.version == sub.c.max_version,
                ),
            )
            .all()
        )

        # Si no hay aprobados, no tocamos nada
        if not new_actives:
            return []

        # Desactivar todo para esas combinaciones (empresa_id, agent, locale)
        (
            db.query(self.model)
            .filter(and_(*base_filters))
            .update({"is_active": False}, synchronize_session=False)
        )

        # Activar los seleccionados
        for pb in new_actives:
            pb.is_active = True

        db.commit()

        for pb in new_actives:
            db.refresh(pb)

        return new_actives


crud_prompt_block = PromptBlockCRUD()
