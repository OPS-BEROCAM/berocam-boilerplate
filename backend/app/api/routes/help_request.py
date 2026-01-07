# app/api/routes/help_request.py
"""
Rutas unificadas para `HelpRequest`.

Características
---------------
- Listado único con filtros opcionales y paginación. Devuelve siempre `data` y `count`.
- Filtro adicional `not_closed` para traer únicamente estados distintos de 'closed'.
- Un único endpoint de actualización (PUT) que también permite cambiar `status`.
  Si `status='closed'`, admite `closed_by_id` y `closed_at` (UTC) como query params.
- Operaciones estándar: obtener por id, crear y eliminar.
- Contexto multi-tenant: `empresa_id` se valida/fija con `get_empresa_actual`.
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_empresa_actual
from app.models.empresa import Empresa
from app.crud.help_request import crud_help_request
from app.schemas.help_request import (
    HelpRequestOut,
    HelpRequestsOut,        # { data: List[HelpRequestOut], count: int }
    HelpRequestCreate,
    HelpRequestUpdate,      # incluye status? -> se gestiona dentro del PUT
)
from app.core.settings_from_db import SettingsFromDB
from app.utils.datetime_tz import to_utc, convert_datetimes

from datetime import date, datetime, time
from typing import Optional, List, Literal
from app.schemas.help_request import Status as StatusLit, Kind as KindLit

router = APIRouter(prefix="/help-requests", tags=["help-requests"])


def _to_dt_start(d: Optional[date]) -> Optional[datetime]:
    return datetime.combine(d, time.min) if d else None

def _to_dt_end(d: Optional[date]) -> Optional[datetime]:
    return datetime.combine(d, time.max) if d else None

# --------------------------------------------------------------------------- LIST
@router.get("/", response_model=HelpRequestsOut)
def list_help_requests(
    # --- filtros opcionales ---
    session_id: Optional[UUID] = Query(None, description="Filtrar por sesión"),
    user_q: Optional[str] = Query(
        None,
        description="Busca en usuario (email, nombre, apellidos) o canal_id asociado",
    ),
    canal_id: Optional[str] = Query(
        None, description="Coincidencia exacta con usuarios_canal.canal_id"
    ),
    status_in: Optional[List[StatusLit]] = Query(
        None,
        alias="status_in",
        description="Lista de estados: pending|in_progress|closed",
    ),
    kind_in: Optional[List[KindLit]] = Query(
        None,
        alias="kind_in",
        description="Lista de tipos: user_request|bot_issue|notification",
    ),
    not_closed: bool = Query(
        False, description="Si True y no hay status_in, excluye 'closed'"
    ),
    date_from: Optional[date] = Query(None, description="YYYY-MM-DD (created_at >=)"),
    date_to: Optional[date]   = Query(None, description="YYYY-MM-DD (created_at <=)"),

    # --- orden y paginación ---
    order_by: Literal["created_at", "updated_at"] = Query("created_at"),
    order_dir: Literal["asc", "desc"] = Query("desc"),
    limit: int = Query(100, ge=1, le=2000),
    offset: int = Query(0, ge=0),

    # --- dependencias ---
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    """
    Listado único con filtros opcionales.

    - `user_q`: busca en usuario (email, nombre, apellidos) **o** en `usuarios_canal.canal_id`.
    - `status_in` / `kind_in`: listas de filtros; si no se pasan, no filtran.
    - `not_closed`: si es True y no se pasó `status_in`, excluye `closed`.
    - `date_from` / `date_to`: rango sobre `created_at` (incluyente).
    """
    tz_name = SettingsFromDB.get_empresa_timezone(db, empresa.id)
    created_from = to_utc(_to_dt_start(date_from), tz_name)
    created_to = to_utc(_to_dt_end(date_to), tz_name)

    items, total = crud_help_request.list(
        db,
        empresa_id=empresa.id,
        session_id=session_id,
        user_q=user_q,
        canal_id=canal_id,
        status_in=status_in,
        kind_in=kind_in,
        exclude_closed=(not status_in) and bool(not_closed),
        created_from=created_from,
        created_to=created_to,
        order_by=order_by,
        order_dir=order_dir,
        limit=limit,
        offset=offset,
        with_count=True,
    )
    return HelpRequestsOut(
        data=convert_datetimes(items, tz_name),
        count=total,
    )


# --------------------------------------------------------------------------- LIST
@router.get("/l2", response_model=HelpRequestsOut)
def list_help_requests2(
    # --- filtros opcionales ---
    session_id: Optional[UUID] = Query(None, description="Filtrar por sesión"),
    status_: Optional[str] = Query(None, alias="status", description="pending | in_progress | closed"),
    kind: Optional[str] = Query(None, description="Tipo/categoría"),
    not_closed: bool = Query(False, description="Si es True, devuelve solo estados != 'closed'"),
    # --- orden y paginación ---
    order_by: str = Query("created_at", pattern="^(created_at|updated_at)$"),
    order_dir: str = Query("desc", pattern="^(asc|desc)$"),
    limit: int = Query(100, ge=1, le=2000),
    offset: int = Query(0, ge=0),
    # --- dependencias ---
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    """
    Listado único con filtros opcionales.

    Devuelve:
      - `data`: lista de `HelpRequestOut`.
      - `count`: total de filas sin paginar.
    """
    tz_name = SettingsFromDB.get_empresa_timezone(db, empresa.id)

    items, total = crud_help_request.list(
        db,
        empresa_id=empresa.id,
        session_id=session_id,
        status=status_,
        kind=kind,
        exclude_closed=not_closed and status_ is None,  # si ya se pasó `status`, prima la igualdad exacta
        order_by=order_by,
        order_dir=order_dir,
        limit=limit,
        offset=offset,
        with_count=True,
    )
    return HelpRequestsOut(data=convert_datetimes(items, tz_name), count=total)


# ----------------------------------------------------------------------------- GET
@router.get("/{help_request_id}", response_model=HelpRequestOut)
def get_help_request(
    help_request_id: UUID,
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    """Obtiene una `HelpRequest` por ID validando empresa."""
    obj = crud_help_request.get(db, help_request_id)
    if not obj or obj.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="HelpRequest no encontrado")
    tz_name = SettingsFromDB.get_empresa_timezone(db, empresa.id)
    return convert_datetimes(obj, tz_name)


# --------------------------------------------------------------------------- CREATE
@router.post("/", response_model=HelpRequestOut, status_code=status.HTTP_201_CREATED)
def create_help_request(
    data: HelpRequestCreate,
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    """Crea una `HelpRequest`. `empresa_id` se fuerza desde el contexto actual."""
    try:
        payload = data.model_dump()
        payload["empresa_id"] = empresa.id
        created = crud_help_request.create(db, obj=HelpRequestCreate(**payload))
        return created
    except SQLAlchemyError as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Error al crear HelpRequest: {e}")


# ---------------------------------------------------------------------------- UPDATE
@router.put("/{help_request_id}", response_model=HelpRequestOut)
def update_help_request(
    help_request_id: UUID,
    data: HelpRequestUpdate,   # summary?, kind?, status?
    # Metadatos de cierre opcionales, sólo si se cierra en esta llamada:
    closed_by_id: Optional[UUID] = Query(
        None, description="Quien cierra (opcional, sólo si status='closed')"
    ),
    closed_at: Optional[datetime] = Query(
        None, description="Momento de cierre en UTC (opcional, sólo si status='closed')"
    ),
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    """
    Actualiza una `HelpRequest`. Si en el body llega `status`:
      - `closed`: aplica cierre (y usa `closed_by_id`/`closed_at` si se pasan).
      - `pending` o `in_progress`: limpia marcas de cierre.
    Si no llega `status`, actualiza solo los campos generales.
    """
    tz_name = SettingsFromDB.get_empresa_timezone(db, empresa.id)
    obj = crud_help_request.get(db, help_request_id)
    if not obj or obj.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="HelpRequest no encontrado")

    try:
        payload = data.model_dump(exclude_unset=True)
        status_in_body = payload.get("status", None)

        if status_in_body is not None:
            # aplicar campos no-status primero (si hay)
            fields_without_status = {k: v for k, v in payload.items() if k != "status"}
            if fields_without_status:
                from app.schemas.help_request import HelpRequestUpdate as _Update
                obj = crud_help_request.update(db, help_request_id, _Update(**fields_without_status))

            # ahora el estado con la lógica de cierre/reapertura
            from app.schemas.help_request import HelpRequestUpdateStatus as _UpdateStatus
            updated = crud_help_request.update_status(
                db,
                help_request_id,
                _UpdateStatus(status=status_in_body),
                closed_by_id=closed_by_id,
                closed_at_utc=to_utc(closed_at, tz_name) if closed_at else None,
            )
            return convert_datetimes(updated, tz_name)

        # sin status: update normal
        updated = crud_help_request.update(db, help_request_id, data)
        return convert_datetimes(updated, tz_name)

    except SQLAlchemyError as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Error al actualizar HelpRequest: {e}")


# ----------------------------------------------------------------------------- DELETE
@router.delete("/{help_request_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_help_request(
    help_request_id: UUID,
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    """Elimina una `HelpRequest` por ID validando empresa."""
    obj = crud_help_request.get(db, help_request_id)
    if not obj or obj.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="HelpRequest no encontrado")
    try:
        crud_help_request.delete(db, help_request_id)
        return None
    except SQLAlchemyError as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"No se pudo eliminar: {e}")
