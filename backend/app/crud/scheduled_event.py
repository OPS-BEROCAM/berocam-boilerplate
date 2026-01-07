from datetime import timezone, date, datetime, time as dtime
from typing import List, Optional
from uuid import UUID
from sqlalchemy.orm import Session
from sqlalchemy import select, and_

from zoneinfo import ZoneInfo

from app.core.settings_from_db import SettingsFromDB
from app.models.scheduled_event import ScheduledEvent


def _combine_to_utc(run_date: date, run_time: Optional[dtime], tz_name: str) -> datetime:
    """
    Combina fecha+hora en la zona de la empresa y devuelve datetime naive en UTC.
    """
    base_time = run_time or dtime(0, 0)
    local_dt = datetime.combine(run_date, base_time)
    try:
        local_dt = local_dt.replace(tzinfo=ZoneInfo(tz_name))
        utc_dt = local_dt.astimezone(ZoneInfo("UTC"))
    except Exception:
        utc_dt = local_dt.replace(tzinfo=timezone.utc)
    return utc_dt.replace(tzinfo=None)


def _apply_timezone_fields(ev: ScheduledEvent, tz_name: str) -> ScheduledEvent:
    """
    Ajusta run_date/run_time al timezone de la empresa a partir de run_dt_utc.
    """
    if not getattr(ev, "run_dt_utc", None):
        return ev
    try:
        local = ev.run_dt_utc.replace(tzinfo=timezone.utc).astimezone(ZoneInfo(tz_name))
    except Exception:
        local = ev.run_dt_utc.replace(tzinfo=timezone.utc)
    ev.run_date = local.date()
    ev.run_time = local.time().replace(microsecond=0)
    return ev


class CRUDScheduledEvent:
    def create(self, db: Session, empresa_id: UUID, obj_in) -> ScheduledEvent:
        tz_name = SettingsFromDB.get_empresa_timezone(db, empresa_id)
        run_dt_utc = _combine_to_utc(obj_in.run_date, obj_in.run_time, tz_name)
        obj = ScheduledEvent(
            **obj_in.model_dump(),
            empresa_id=empresa_id,
            run_dt_utc=run_dt_utc,
            # Persistimos componentes en UTC para mantener coherencia histórica
            run_date=run_dt_utc.date(),
            run_time=run_dt_utc.time(),
        )
        db.add(obj)
        db.commit()
        db.refresh(obj)
        # Devuelve fechas/horas ya adaptadas a la TZ de la empresa
        return _apply_timezone_fields(obj, tz_name)

    def due_today(self, db: Session, empresa_id: UUID, today: date, now_time: Optional[dtime]) -> List[ScheduledEvent]:
        """
        Mantiene compatibilidad de firma; ignora today/now_time y dispara por run_dt_utc <= now_utc.
        """
        tz_name = SettingsFromDB.get_empresa_timezone(db, empresa_id)
        now_utc = datetime.utcnow()
        q = (
            select(ScheduledEvent)
            .where(
                ScheduledEvent.empresa_id == empresa_id,
                ScheduledEvent.sent == False,  # noqa: E712
                ScheduledEvent.run_dt_utc <= now_utc,
            )
            .order_by(ScheduledEvent.run_dt_utc.asc())
        )
        events = db.execute(q).scalars().all()
        return [_apply_timezone_fields(ev, tz_name) for ev in events]

    def mark_sent(self, db: Session, obj: ScheduledEvent) -> None:
        obj.sent = True
        obj.sent_at = datetime.utcnow()
        db.commit(); db.refresh(obj)
    
    def get(self, db: Session, id: UUID, empresa_id: UUID) -> ScheduledEvent | None:
        ev = db.query(ScheduledEvent).filter(
            ScheduledEvent.id == id,
            ScheduledEvent.empresa_id == empresa_id,
        ).first()
        if ev:
            tz_name = SettingsFromDB.get_empresa_timezone(db, empresa_id)
            return _apply_timezone_fields(ev, tz_name)
        return None
        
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
