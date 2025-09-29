# app/api/routes/help_request.py
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError
from uuid import UUID
from typing import List, Optional

from app.api.deps import get_empresa_actual, get_db
from app.models.empresa import Empresa
from app.crud.help_request import crud_help_request
from app.schemas.help_request import (
    HelpRequestOut,
    HelpRequestCreate,       # session_id, empresa_id (lo fijamos aquí), user_id|None, summary, kind
    HelpRequestUpdate,       # summary?, kind?, status? (si lo permites aquí)
    HelpRequestUpdateStatus, # status in ['pending','in_progress','closed'] (+ opcionales closed_* si lo incluyes)
    HelpRequestClose,        # closed_by_id?: UUID, closed_at?: datetime
)

router = APIRouter(prefix="/help-requests", tags=["help-requests"])


@router.get("/", response_model=List[HelpRequestOut])
def listar_help_requests(
    status_: Optional[str] = None,
    kind: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    return crud_help_request.list_by_empresa(
        db, empresa_id=empresa.id, status=status_, kind=kind, limit=limit, offset=offset
    )


@router.get("/session/{session_id}", response_model=List[HelpRequestOut])
def listar_por_sesion(
    session_id: UUID,
    limit: int = 100,
    offset: int = 0,
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    return crud_help_request.list_by_session(
        db, empresa_id=empresa.id, session_id=session_id, limit=limit, offset=offset
    )


@router.get("/pending", response_model=List[HelpRequestOut])
def listar_pendientes(
    limit: int = 100,
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    return crud_help_request.list_pending_by_empresa(db, empresa_id=empresa.id, limit=limit)


@router.get("/{help_request_id}", response_model=HelpRequestOut)
def obtener_help_request(
    help_request_id: UUID,
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    obj = crud_help_request.get(db, help_request_id)
    if not obj or obj.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="HelpRequest no encontrado")
    return obj


@router.post("/", response_model=HelpRequestOut, status_code=status.HTTP_201_CREATED)
def crear_help_request(
    data: HelpRequestCreate,
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    try:
        # Forzamos empresa_id desde el contexto multi-tenant
        payload = data.model_dump()
        payload["empresa_id"] = empresa.id
        created = crud_help_request.create(db, obj=HelpRequestCreate(**payload))
        return created
    except SQLAlchemyError as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Error al crear HelpRequest: {e}")


@router.put("/{help_request_id}", response_model=HelpRequestOut)
def actualizar_help_request(
    help_request_id: UUID,
    data: HelpRequestUpdate,
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    obj = crud_help_request.get(db, help_request_id)
    if not obj or obj.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="HelpRequest no encontrado")
    try:
        updated = crud_help_request.update(db, help_request_id, data)
        return updated
    except SQLAlchemyError as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Error al actualizar HelpRequest: {e}")


@router.patch("/{help_request_id}/status", response_model=HelpRequestOut)
def actualizar_estado(
    help_request_id: UUID,
    data: HelpRequestUpdateStatus,  # status: Literal['pending','in_progress','closed'] (+ opcionales)
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    obj = crud_help_request.get(db, help_request_id)
    if not obj or obj.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="HelpRequest no encontrado")
    try:
        updated = crud_help_request.set_status(db, help_request_id, data)
        return updated
    except SQLAlchemyError as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Error al actualizar estado: {e}")


@router.post("/{help_request_id}/in-progress", response_model=HelpRequestOut)
def marcar_en_progreso(
    help_request_id: UUID,
    by_user_id: Optional[UUID] = None,  # si quieres registrar quién lo toma
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    obj = crud_help_request.get(db, help_request_id)
    if not obj or obj.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="HelpRequest no encontrado")
    try:
        updated = crud_help_request.mark_in_progress(db, help_request_id, by_user_id=by_user_id)
        return updated
    except SQLAlchemyError as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"No se pudo marcar en progreso: {e}")


@router.post("/{help_request_id}/close", response_model=HelpRequestOut)
def cerrar_help_request(
    help_request_id: UUID,
    data: HelpRequestClose,  # closed_by_id?: UUID, closed_at?: datetime
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    obj = crud_help_request.get(db, help_request_id)
    if not obj or obj.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="HelpRequest no encontrado")
    try:
        updated = crud_help_request.close(
            db,
            help_request_id=help_request_id,
            closed_by_id=data.closed_by_id,
            closed_at_utc=data.closed_at,
        )
        return updated
    except SQLAlchemyError as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"No se pudo cerrar: {e}")


@router.delete("/{help_request_id}", status_code=status.HTTP_204_NO_CONTENT)
def eliminar_help_request(
    help_request_id: UUID,
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    obj = crud_help_request.get(db, help_request_id)
    if not obj or obj.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="HelpRequest no encontrado")
    try:
        crud_help_request.delete(db, help_request_id)
        return None
    except SQLAlchemyError as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"No se pudo eliminar: {e}")
