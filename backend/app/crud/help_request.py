# app/crud/crud_help_request.py
"""
CRUD compacto y documentado para gestionar `HelpRequest`.

Funciones clave
---------------
- list(...): listado único con filtros opcionales, orden, paginación y opción de conteo.
  Incluye `exclude_closed` para devolver únicamente items con estado != 'closed'.
- update(...): actualización parcial; si incluye `status`, aplica efectos secundarios coherentes.
- update_status(...): cambio de estado centralizado con efectos de cierre/reapertura.
- get / create / delete: operaciones estándar.

Ejemplos de uso
---------------
items, total = crud_help_request.list(
    db,
    empresa_id=empresa.id,
    exclude_closed=True,   # solo pendientes o en progreso
    order_by="updated_at",
    order_dir="desc",
    limit=50,
    offset=0,
    with_count=True,
)
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional, Tuple, Sequence
from uuid import UUID

from sqlalchemy import select, and_, func, asc, desc
from sqlalchemy.orm import Session

from app.models.help_request import HelpRequest
from app.schemas.help_request import (
    HelpRequestCreate,        # session_id, user_id|None, empresa_id, summary, kind
    HelpRequestUpdate,        # summary?, kind?, status?
    HelpRequestUpdateStatus,  # status (pending|in_progress|closed)
)

__all__ = ["CRUDHelpRequest", "crud_help_request"]

OrderField = str  # "created_at" | "updated_at"
OrderDir = str    # "asc" | "desc"


class CRUDHelpRequest:
    # --------------------------------------------------------------------- GET
    def get(self, db: Session, help_request_id: UUID) -> Optional[HelpRequest]:
        """Recupera una solicitud por su ID."""
        return db.get(HelpRequest, help_request_id)

    # -------------------------------------------------------------- LIST (único)
    def list(
        self,
        db: Session,
        *,
        empresa_id: Optional[UUID] = None,
        session_id: Optional[UUID] = None,
        status: Optional[str] = None,     # 'pending' | 'in_progress' | 'closed'
        kind: Optional[str] = None,
        exclude_closed: bool = False,     # << NUEVO: excluir 'closed'
        order_by: OrderField = "created_at",
        order_dir: OrderDir = "desc",
        limit: int = 100,
        offset: int = 0,
        with_count: bool = False,
    ) -> Sequence[HelpRequest] | Tuple[Sequence[HelpRequest], int]:
        """
        Obtiene un listado de `HelpRequest` con filtros y ordenación.

        - Si `status` está definido, se aplica igualdad exacta.
        - Si `exclude_closed=True`, añade condición `status != 'closed'` (se ignora si `status` ya viene).
        """
        conds = []
        if empresa_id:
            conds.append(HelpRequest.empresa_id == empresa_id)
        if session_id:
            conds.append(HelpRequest.session_id == session_id)
        if status:
            conds.append(HelpRequest.status == status)
        elif exclude_closed:
            conds.append(HelpRequest.status != "closed")
        if kind:
            conds.append(HelpRequest.kind == kind)

        if order_by not in {"created_at", "updated_at"}:
            order_by = "created_at"
        col = getattr(HelpRequest, order_by)
        ordering = asc(col) if order_dir == "asc" else desc(col)

        base_stmt = select(HelpRequest).where(and_(*conds)) if conds else select(HelpRequest)
        stmt = base_stmt.order_by(ordering).limit(limit).offset(offset)

        items = db.execute(stmt).scalars().all()

        if not with_count:
            return items

        count_stmt = select(func.count()).select_from(base_stmt.subquery())
        total = db.scalar(count_stmt) or 0
        return items, total

    # ------------------------------------------------------------------ CREATE
    def create(self, db: Session, obj: HelpRequestCreate) -> HelpRequest:
        """Crea una nueva `HelpRequest`."""
        data = obj.model_dump()
        db_obj = HelpRequest(**data)  # status por defecto en el modelo (p. ej. 'pending')
        db.add(db_obj)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    # ------------------------------------------------------------------- UPDATE
    def update(
        self,
        db: Session,
        help_request_id: UUID,
        obj: HelpRequestUpdate,
    ) -> Optional[HelpRequest]:
        """
        Actualiza campos de una `HelpRequest`. Si el payload incluye `status`,
        aplica los mismos efectos secundarios que `update_status`.
        """
        db_obj = db.get(HelpRequest, help_request_id)
        if not db_obj:
            return None

        payload = obj.model_dump(exclude_unset=True)
        status = payload.pop("status", None)

        for k, v in payload.items():
            setattr(db_obj, k, v)

        if status is not None:
            self._apply_status_mutations(db_obj, status)

        db.add(db_obj)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    # ----------------------------------------------------------- UPDATE STATUS
    def update_status(
        self,
        db: Session,
        help_request_id: UUID,
        obj: HelpRequestUpdateStatus,
        *,
        closed_by_id: Optional[UUID] = None,
        closed_at_utc: Optional[datetime] = None,
    ) -> Optional[HelpRequest]:
        """Cambia el estado con efectos de cierre/reapertura coherentes."""
        db_obj = db.get(HelpRequest, help_request_id)
        if not db_obj:
            return None

        self._apply_status_mutations(
            db_obj,
            obj.status,
            closed_by_id=closed_by_id,
            closed_at_utc=closed_at_utc,
        )

        db.add(db_obj)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    # ------------------------------------------------------------------- DELETE
    def delete(self, db: Session, help_request_id: UUID) -> Optional[HelpRequest]:
        """Elimina una `HelpRequest` por ID."""
        db_obj = db.get(HelpRequest, help_request_id)
        if not db_obj:
            return None
        db.delete(db_obj)
        db.commit()
        return db_obj

    # -------------------------------------------------------- helpers internos
    @staticmethod
    def _apply_status_mutations(
        db_obj: HelpRequest,
        status: str,
        *,
        closed_by_id: Optional[UUID] = None,
        closed_at_utc: Optional[datetime] = None,
    ) -> None:
        """
        Aplica efectos secundarios al mutar `status`.

        - Si `status == 'closed'`:
            * `closed_at` := `closed_at_utc` o `datetime.utcnow()` (si existe).
            * `closed_by_id` := `closed_by_id` (si existe).
        - Si `status in {'pending','in_progress'}`:
            * Limpia `closed_at` y `closed_by_id` (si existen).
        """
        db_obj.status = status

        if status == "closed":
            if hasattr(db_obj, "closed_at"):
                setattr(db_obj, "closed_at", closed_at_utc or datetime.utcnow())
            if hasattr(db_obj, "closed_by_id"):
                setattr(db_obj, "closed_by_id", closed_by_id)
        else:
            if hasattr(db_obj, "closed_at"):
                setattr(db_obj, "closed_at", None)
            if hasattr(db_obj, "closed_by_id"):
                setattr(db_obj, "closed_by_id", None)


crud_help_request = CRUDHelpRequest()
