from datetime import timezone, date, datetime, time as dtime
from typing import List, Optional
from uuid import UUID
from sqlalchemy.orm import Session
from sqlalchemy import select, and_
from app.models.scheduled_event import ScheduledEvent

class CRUDScheduledEvent:
    def create(self, db: Session, empresa_id: UUID, obj_in) -> ScheduledEvent:
        obj = ScheduledEvent(**obj_in.model_dump(), empresa_id=empresa_id)
        db.add(obj); db.commit(); db.refresh(obj)
        return obj

    def due_today(self, db: Session, empresa_id: UUID, today: date, now_time: Optional[dtime]) -> List[ScheduledEvent]:
        q = select(ScheduledEvent).where(
            ScheduledEvent.empresa_id == empresa_id,
            ScheduledEvent.sent == False,  # noqa: E712
            ScheduledEvent.run_date <= today,
        )
        # si hay hora, sólo los que ya pasaron su hora
        if now_time:
            q = q.where(
                (ScheduledEvent.run_date < today) |
                and_(ScheduledEvent.run_date == today,
                     (ScheduledEvent.run_time.is_(None) | (ScheduledEvent.run_time <= now_time)))
            )
        return db.execute(q).scalars().all()

    def mark_sent(self, db: Session, obj: ScheduledEvent) -> None:
        obj.sent = True
        obj.sent_at = datetime.utcnow()
        db.commit(); db.refresh(obj)
    
    def get(self, db: Session, id: UUID, empresa_id: UUID) -> ScheduledEvent | None:
        return db.query(ScheduledEvent).filter(
            ScheduledEvent.id == id,
            ScheduledEvent.empresa_id == empresa_id,
        ).first()
        
    def mark_action(
        self,
        db: Session,
        ev: ScheduledEvent,
        *,
        action: str,               # "confirm" | "cancel" | "modify"
        channel: str = "email",    # por ahora
    ) -> ScheduledEvent:
        # idempotencia: si ya hay acción, no la sobreescribas
        if not ev.user_action:
            ev.user_action = action
            ev.action_channel = channel
            ev.action_at = datetime.now(timezone.utc).replace(tzinfo=None)  # SQL Server sin TZ
            # normalmente también marcamos 'sent' para que no se reprograme
            if not ev.sent:
                ev.sent = True
                ev.sent_at = ev.action_at
            db.add(ev)
            db.commit()
            db.refresh(ev)
        return ev

crud_scheduled_event = CRUDScheduledEvent()