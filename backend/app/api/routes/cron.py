# app/api/routes/cron.py
from fastapi import APIRouter, Depends, Header, HTTPException, Path, Query
from sqlalchemy.orm import Session
from app.api.deps import get_db, get_empresa_actual
from app.models.empresa import Empresa
from app.core.config import settings
from app.services.cron_runner import process_due_events
from app.services.chat_audit import run_chat_audit

router = APIRouter(prefix="/cron", tags=["cron"])

@router.post("/run-daily")
def run_daily(
    dominio: str = Path(...),  # /api/v1/{dominio}/cron/run-daily
    x_cron_key: str = Header(default=None),
    db: Session = Depends(get_db),
    empresa: Empresa = Depends(get_empresa_actual),
    debug: bool = Query(False),
    dry: bool = Query(False)
):
    hdr = (x_cron_key or "").strip()
    secret = (settings.CRON_SECRET or "").strip()
    if not hdr:
        raise HTTPException(status_code=400, detail="Missing X-Cron-Key")
    if not secret:
        raise HTTPException(status_code=500, detail="CRON_SECRET not configured")
    if hdr != secret:
        raise HTTPException(status_code=401, detail="Unauthorized")

    # 1) Eventos programados
    events_metrics = process_due_events(db, empresa_id=empresa.id, dominio=dominio, debug=debug, dry_run=dry)
    
    # 2) Auditoría de sesiones de chat
    audit_metrics = run_chat_audit(db, empresa_id=empresa.id, dominio=dominio, debug=debug, dry_run=dry)
    
    # 3) Se devuelve ambas métricas juntas
    return {
        "scheduled_events": events_metrics,
        "chat_audit": audit_metrics,
    }