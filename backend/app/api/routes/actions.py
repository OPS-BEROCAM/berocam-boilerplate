from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session
from uuid import UUID
from typing import Optional

from app.api.deps import get_db, get_empresa_actual
from app.models.empresa import Empresa
from app.services.action_tokens import verify_action_token
from app.crud.orden_servicio import crud_orden_servicio
from app.schemas.orden_servicio import EstadoOrden
from app.core.config import settings

# NUEVO: persistir acción en el evento programado
from app.crud.scheduled_event import crud_scheduled_event

router = APIRouter(prefix="/actions", tags=["actions"])


def _get_orden_checked(db: Session, empresa_id: UUID, orden_id: UUID):
    orden = crud_orden_servicio.get_by_id(db, orden_id=orden_id, empresa_id=empresa_id)
    if not orden:
        raise HTTPException(status_code=404, detail="Orden no encontrada")
    return orden


def _maybe_mark_event_action(
    db: Session,
    *,
    empresa_id: UUID,
    ev_id: Optional[UUID],
    action: str,                 # "confirm" | "cancel" | "modify"
    channel: str = "email",
) -> None:
    """
    Si tenemos ev_id, marcamos en scheduled_event la acción del usuario.
    Es idempotente (si ya está marcada, no la sobreescribe).
    """
    if not ev_id:
        return
    ev = crud_scheduled_event.get(db, id=ev_id, empresa_id=empresa_id)
    if ev:
        crud_scheduled_event.mark_action(db, ev, action=action, channel=channel)


@router.get("/confirm")
def action_confirm(
    dominio: str,
    token: str = Query(...),
    ev_id: Optional[UUID] = Query(default=None, description="ID del scheduled_event (opcional)"),
    db: Session = Depends(get_db),
):
    data = verify_action_token(token)
    if not data or data.get("action") != "confirm":
        raise HTTPException(status_code=400, detail="Token inválido")
    
    if dominio != data["dominio"]:
        raise HTTPException(status_code=400, detail="Dominio de la URL y del token no coinciden")

    empresa_id = UUID(data["empresa_id"])
    orden_id = UUID(data["orden_id"])
    dominio = data["dominio"]

    # si el token ya trae ev_id, úsalo si no llegó por query
    if not ev_id and "ev_id" in data and data["ev_id"]:
        try:
            ev_id = UUID(str(data["ev_id"]))
        except Exception:
            ev_id = None

    orden = _get_orden_checked(db, empresa_id, orden_id)
    crud_orden_servicio.set_estado(db, orden_id=orden.id, estado=EstadoOrden.confirmada)

    # persistir acción en scheduled_event (si tenemos ev_id)
    _maybe_mark_event_action(db, empresa_id=empresa_id, ev_id=ev_id, action="confirm")

    # Redirige a una página “OK” del frontend (o devuelve JSON si prefieres)
    url_ok = f"{settings.FRONTEND_HOST}/{dominio}/acciones/resultado?accion=confirmada&orden={orden.id}"
    return RedirectResponse(url=url_ok, status_code=303)


@router.get("/cancel")
def action_cancel(
    dominio:str,
    token: str = Query(...),
    ev_id: Optional[UUID] = Query(default=None, description="ID del scheduled_event (opcional)"),
    db: Session = Depends(get_db),
):
    data = verify_action_token(token)
    if not data or data.get("action") != "cancel":
        raise HTTPException(status_code=400, detail="Token inválido")

    empresa_id = UUID(data["empresa_id"])
    orden_id = UUID(data["orden_id"])
    dominio = data["dominio"]

    if not ev_id and "ev_id" in data and data["ev_id"]:
        try:
            ev_id = UUID(str(data["ev_id"]))
        except Exception:
            ev_id = None

    orden = _get_orden_checked(db, empresa_id, orden_id)
    crud_orden_servicio.set_estado(db, orden_id=orden.id, estado=EstadoOrden.cancelada)

    _maybe_mark_event_action(db, empresa_id=empresa_id, ev_id=ev_id, action="cancel")

    url_ok = f"{settings.FRONTEND_HOST}/{dominio}/acciones/resultado?accion=cancelada&orden={orden.id}"
    return RedirectResponse(url=url_ok, status_code=303)


# @router.get("/modify")
# def action_modify(
#     dominio:str,
#     token: str = Query(...),
#     ev_id: Optional[UUID] = Query(default=None, description="ID del scheduled_event (opcional)"),
#     db: Session = Depends(get_db),
# ):
#     data = verify_action_token(token)
#     if not data or data.get("action") != "modify":
#         raise HTTPException(status_code=400, detail="Token inválido")

#     empresa_id = UUID(data["empresa_id"])
#     orden_id = UUID(data["orden_id"])
#     dominio = data["dominio"]

#     if not ev_id and "ev_id" in data and data["ev_id"]:
#         try:
#             ev_id = UUID(str(data["ev_id"]))
#         except Exception:
#             ev_id = None

#     # Validar que la orden existe (aunque aquí no cambiamos estado)
#     _get_orden_checked(db, empresa_id, orden_id)

#     _maybe_mark_event_action(db, empresa_id=empresa_id, ev_id=ev_id, action="modify")

#     # Redirige al flujo de reagendar en el frontend con la orden
#     url_front = f"{settings.FRONTEND_HOST}/{dominio}/planning/reagendar?ordenId={orden_id}"
#     return RedirectResponse(url=url_front, status_code=303)