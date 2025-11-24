from __future__ import annotations

from typing import List, Optional
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.empresa_function import EmpresaFunction
from app.schemas.empresa_function import EmpresaFunctionCreate


class CRDEmpresaFunction:
    """
    CRUD para la relación empresa ↔ función (empresa_function).

    Representa qué funciones globales (llm_function) están habilitadas
    para un tenant concreto.

    Modelo de datos:
    - empresa_id (PK1)
    - function_id (PK2)
    - is_enabled: permite deshabilitar una función sin borrarla de la relación.
    """

    model = EmpresaFunction

    # -------- GETs --------

    def get(
        self,
        db: Session,
        *,
        empresa_id: UUID,
        function_id: UUID,
    ) -> Optional[EmpresaFunction]:
        """
        Devuelve la relación empresa-función, o None si no existe.
        """
        return (
            db.query(self.model)
            .filter(
                self.model.empresa_id == empresa_id,
                self.model.function_id == function_id,
            )
            .first()
        )

    def list_for_empresa(
        self,
        db: Session,
        *,
        empresa_id: UUID,
    ) -> List[EmpresaFunction]:
        """
        Devuelve todas las funciones asociadas a una empresa.
        Incluye tanto habilitadas (is_enabled=True) como deshabilitadas.
        """
        return (
            db.query(self.model)
            .filter(self.model.empresa_id == empresa_id)
            .all()
        )

    # -------- UPSERT --------

    def upsert(
        self,
        db: Session,
        *,
        obj_in: EmpresaFunctionCreate,
    ) -> EmpresaFunction:
        """
        Crea o actualiza la habilitación de una función para una empresa:

        - Si la relación empresa+función no existe → la crea.
        - Si ya existe → actualiza el campo is_enabled.

        Esto es útil desde un endpoint que recibe un “toggle” de checkboxes.
        """
        db_obj = self.get(
            db,
            empresa_id=obj_in.empresa_id,
            function_id=obj_in.function_id,
        )

        if db_obj:
            db_obj.is_enabled = obj_in.is_enabled
        else:
            db_obj = self.model(**obj_in.model_dump())
            db.add(db_obj)

        db.commit()
        db.refresh(db_obj)
        return db_obj

    # -------- DELETE --------

    def delete(
        self,
        db: Session,
        *,
        empresa_id: UUID,
        function_id: UUID,
    ) -> None:
        """
        Elimina la relación empresa-función por completo.

        En muchos casos preferirás usar upsert con is_enabled=False
        (marcar como deshabilitada) en lugar de borrar filas, pero
        el delete existe por si quieres “limpiar” relaciones huérfanas
        o hacer housekeeping.
        """
        db_obj = self.get(db, empresa_id=empresa_id, function_id=function_id)
        if db_obj:
            db.delete(db_obj)
            db.commit()


crud_empresa_function = CRDEmpresaFunction()
