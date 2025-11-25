from __future__ import annotations

from typing import List, Optional, Tuple
from uuid import UUID

from sqlalchemy.orm import Session
from sqlalchemy import func

from app.models.llm_function import LlmFunction
from app.schemas.llm_function import (
    LlmFunctionCreate,
    LlmFunctionUpdate,
)


class CRUDLlmFunction:
    """
    CRUD para el catálogo global de funciones LLM (llm_function).

    Este catálogo define las “funciones de producto” que la plataforma soporta:
    - code: código estable definido por el usuario (ej. "calendar", "orders").
    - name, description, category: metadatos de negocio.
    - is_active: permite despublicar una función sin borrarla de la historia.

    NOTA: Aquí no se gestiona qué empresas tienen habilitada la función,
    eso va en CRDEmpresaFunction.
    """

    model = LlmFunction

    # -------- GETs --------

    def get(self, db: Session, *, id: UUID) -> Optional[LlmFunction]:
        """
        Devuelve una función por id, o None si no existe.
        """
        return db.get(self.model, id)

    def get_by_code(self, db: Session, *, code: str) -> Optional[LlmFunction]:
        """
        Devuelve una función por su código único (code), o None si no existe.
        """
        return (
            db.query(self.model)
            .filter(self.model.code == code)
            .first()
        )

    # -------- LIST --------

    def list(
        self,
        db: Session,
        *,
        search: Optional[str] = None,
        category: Optional[str] = None,
        is_active: Optional[bool] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> Tuple[List[LlmFunction], int]:
        """
        Lista funciones con filtros opcionales y devuelve (items, total).

        - search: texto libre sobre code, name o description.
        - category: filtra por categoría.
        - is_active: filtra por activo/inactivo.
        """
        query = db.query(self.model)

        if search:
            like = f"%{search}%"
            query = query.filter(
                (self.model.code.ilike(like))
                | (self.model.name.ilike(like))
                | (self.model.description.ilike(like))
            )

        if category:
            query = query.filter(self.model.category == category)

        if is_active is not None:
            query = query.filter(self.model.is_active == is_active)

        total = query.order_by(None).with_entities(func.count()).scalar() or 0

        items = (
            query
            .order_by(self.model.category, self.model.code)
            .offset(offset)
            .limit(limit)
            .all()
        )

        return items, total

    # -------- CREATE --------

    def create(
        self,
        db: Session,
        *,
        obj_in: LlmFunctionCreate,
    ) -> LlmFunction:
        """
        Crea una nueva función global.

        - Valida el code, name, etc. vía Pydantic en LlmFunctionCreate.
        - Si code no es único, el commit fallará con un error de integridad.
        """
        data = obj_in.model_dump(exclude_unset=True)
        obj = self.model(**data)
        db.add(obj)
        db.commit()
        db.refresh(obj)
        return obj

    # -------- UPDATE --------

    def update(
        self,
        db: Session,
        *,
        db_obj: LlmFunction,
        obj_in: LlmFunctionUpdate,
    ) -> LlmFunction:
        """
        Actualiza una función existente.

        - Solo actualiza los campos presentes en obj_in (exclude_unset).
        - No permite cambiar el código (code) desde aquí por simplicidad.
        """
        data = obj_in.model_dump(exclude_unset=True)
        for field, value in data.items():
            setattr(db_obj, field, value)

        db.add(db_obj)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    # -------- DELETE --------

    def delete(
        self,
        db: Session,
        *,
        db_obj: LlmFunction,
    ) -> None:
        """
        Elimina una función global.

        NOTA:
        - Si hay relaciones con empresa_function (empresas que la usan),
          la FK con ON DELETE CASCADE en esa tabla se encargará de limpiar.
        - Usar con cuidado si no quieres perder esa relación histórica.
        """
        db.delete(db_obj)
        db.commit()


crud_llm_function = CRUDLlmFunction()
