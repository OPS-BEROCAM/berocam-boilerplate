# app/crud/crud_help_request.py
from datetime import datetime
from typing import Optional
from uuid import UUID

from sqlalchemy import select, and_
from sqlalchemy.orm import Session

from app.models.help_request import HelpRequest
from app.schemas.help_request import (
    HelpRequestCreate,        # session_id, user_id|None, empresa_id, summary, kind
    HelpRequestUpdate,        # summary?, kind?, status?
    HelpRequestUpdateStatus,  # status (pending|in_progress|closed)
)


class CRUDHelpRequest:
    # ---- GETs / LISTs -------------------------------------------------------
    def get(self, db: Session, help_request_id: UUID) -> Optional[HelpRequest]:
        return db.get(HelpRequest, help_request_id)

    def list_by_empresa(
        self,
        db: Session,
        empresa_id: UUID,
        *,
        status: Optional[str] = None,
        kind: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[HelpRequest]:
        conds = [HelpRequest.empresa_id == empresa_id]
        if status:
            conds.append(HelpRequest.status == status)
        if kind:
            conds.append(HelpRequest.kind == kind)

        q = (
            select(HelpRequest)
            .where(and_(*conds))
            .order_by(HelpRequest.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return db.execute(q).scalars().all()

    def list_by_session(
        self,
        db: Session,
        empresa_id: UUID,
        session_id: UUID,
        *,
        limit: int = 100,
        offset: int = 0,
    ) -> list[HelpRequest]:
        q = (
            select(HelpRequest)
            .where(
                HelpRequest.empresa_id == empresa_id,
                HelpRequest.session_id == session_id,
            )
            .order_by(HelpRequest.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return db.execute(q).scalars().all()

    def list_pending_by_empresa(
        self, db: Session, empresa_id: UUID, *, limit: int = 100
    ) -> list[HelpRequest]:
        q = (
            select(HelpRequest)
            .where(
                HelpRequest.empresa_id == empresa_id,
                HelpRequest.status == "pending",
            )
            .order_by(HelpRequest.created_at.asc())
            .limit(limit)
        )
        return db.execute(q).scalars().all()

    # ---- CREATE --------------------------------------------------------------
    def create(self, db: Session, obj: HelpRequestCreate) -> HelpRequest:
        data = obj.model_dump()
        db_obj = HelpRequest(**data)  # espera: session_id, user_id|None, empresa_id, summary, kind
        # status se inicia en 'pending' por default del modelo o se puede forzar:
        db.add(db_obj); db.commit(); db.refresh(db_obj)
        return db_obj

    # ---- UPDATE genérico -----------------------------------------------------
    def update(self, db: Session, help_request_id: UUID, obj: HelpRequestUpdate) -> Optional[HelpRequest]:
        db_obj = db.get(HelpRequest, help_request_id)
        if not db_obj:
            return None
        for k, v in obj.model_dump(exclude_unset=True).items():
            setattr(db_obj, k, v)
        db.add(db_obj); db.commit(); db.refresh(db_obj)
        return db_obj

    # ---- Cambios de estado convenientes -------------------------------------
    def mark_in_progress(
        self,
        db: Session,
        help_request_id: UUID,
        by_user_id: Optional[UUID] = None,
    ) -> Optional[HelpRequest]:
        """Pone status='in_progress'. No cierra ni toca closed_at."""
        db_obj = db.get(HelpRequest, help_request_id)
        if not db_obj:
            return None
        db_obj.status = "in_progress"
        # opcionalmente registrar quién lo tomó (si quieres otro campo, ajusta aquí)
        if by_user_id:
            # podrías guardar en algún campo de auditoría; aquí no hay, así que lo ignoramos
            pass
        db.add(db_obj); db.commit(); db.refresh(db_obj)
        return db_obj

    def close(
        self,
        db: Session,
        help_request_id: UUID,
        closed_by_id: Optional[UUID] = None,
        closed_at_utc: Optional[datetime] = None,
    ) -> Optional[HelpRequest]:
        """Pone status='closed', fija closed_at y closed_by_id."""
        db_obj = db.get(HelpRequest, help_request_id)
        if not db_obj:
            return None
        db_obj.status = "closed"
        db_obj.closed_by_id = closed_by_id
        db_obj.closed_at = closed_at_utc or datetime.utcnow()
        db.add(db_obj); db.commit(); db.refresh(db_obj)
        return db_obj

    def set_status(
        self,
        db: Session,
        help_request_id: UUID,
        obj: HelpRequestUpdateStatus,
    ) -> Optional[HelpRequest]:
        """Setter directo de estado si prefieres validar con schema."""
        db_obj = db.get(HelpRequest, help_request_id)
        if not db_obj:
            return None
        db_obj.status = obj.status  # el schema valida 'pending'|'in_progress'|'closed'
        if obj.status == "closed":
            # si lo cierras desde aquí, permite indicar opcionalmente closed_by/closed_at en el Update si lo amplías
            if hasattr(obj, "closed_by_id"):
                db_obj.closed_by_id = getattr(obj, "closed_by_id")
            if hasattr(obj, "closed_at") and getattr(obj, "closed_at") is not None:
                db_obj.closed_at = getattr(obj, "closed_at")
            else:
                db_obj.closed_at = datetime.utcnow()
        db.add(db_obj); db.commit(); db.refresh(db_obj)
        return db_obj

    # ---- DELETE --------------------------------------------------------------
    def delete(self, db: Session, help_request_id: UUID) -> Optional[HelpRequest]:
        db_obj = db.get(HelpRequest, help_request_id)
        if not db_obj:
            return None
        db.delete(db_obj); db.commit()
        return db_obj


crud_help_request = CRUDHelpRequest()
