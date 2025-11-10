from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from uuid import UUID
from typing import List

from app.schemas.recurso import RecursoCreate, RecursoRead, RecursoUpdate
from app.schemas.recurso_disponibilidad import (
    RecursoDisponibilidadRead,
    RecursoDisponibilidadUpsertRequest,
)
from app.api.deps import get_db, get_empresa_actual
from app import crud

from app.utils.phone import normalize_phone_for_storage, PhoneNumberError

router = APIRouter(prefix="/recursos", tags=["recursos"])

PHONE_FIELD = "telefono"
DEFAULT_PHONE_REGION = "DO"


def _normalize_recurso_phone_or_422(recurso_obj):
  """
  Lee recurso_obj.telefono, lo normaliza para almacenamiento y,
  si es inválido, lanza HTTPException 422 con loc=["body","telefono"].
  """
  raw_phone = getattr(recurso_obj, PHONE_FIELD, None)

  # Si no viene nada, no hacemos nada (se guardará como None)
  if raw_phone is None:
      return

  try:
      normalized = normalize_phone_for_storage(
          raw_phone,
          default_region=DEFAULT_PHONE_REGION,
      )
      setattr(recurso_obj, PHONE_FIELD, normalized)
  except PhoneNumberError:
      raise HTTPException(
          status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
          detail=[
              {
                  "loc": ["body", PHONE_FIELD],
                  "msg": "PHONE_INVALID",
                  "type": "value_error.phone",
              }
          ],
      )


# GET /recursos
@router.get("/", response_model=List[RecursoRead])
def listar_recursos(
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual)
):
    return crud.crud_recurso.get_by_empresa(db, empresa.id)


# POST /recursos
@router.post("/", response_model=RecursoRead)
def crear_recurso(
    recurso_in: RecursoCreate,
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual)
):
    # Normalizar teléfono (si viene) antes de crear
    _normalize_recurso_phone_or_422(recurso_in)

    # Ignoramos el empresa_id que venga en el body, lo sobrescribimos
    return crud.crud_recurso.create(db, obj_in=recurso_in, empresa_id=empresa.id)


# GET /recursos/{recurso_id}
@router.get("/{recurso_id}", response_model=RecursoRead)
def obtener_recurso(
    recurso_id: UUID,
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual)
):
    recurso = crud.crud_recurso.get(db, recurso_id)
    if recurso is None or recurso.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="Recurso no encontrado")
    return recurso


# PUT /recursos/{recurso_id}
@router.put("/{recurso_id}", response_model=RecursoRead)
def actualizar_recurso(
    recurso_id: UUID,
    recurso_in: RecursoUpdate,
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual)
):
    recurso = crud.crud_recurso.get(db, recurso_id)
    if recurso is None or recurso.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="Recurso no encontrado")

    # Normalizar teléfono (solo si viene en el payload)
    _normalize_recurso_phone_or_422(recurso_in)

    return crud.crud_recurso.update(db, db_obj=recurso, obj_in=recurso_in)


# DELETE /recursos/{recurso_id}
@router.delete("/{recurso_id}")
def eliminar_recurso(
    recurso_id: UUID,
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual)
):
    recurso = crud.crud_recurso.get(db, recurso_id)
    if recurso is None or recurso.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="Recurso no encontrado")
    crud.crud_recurso.remove(db, id=recurso_id)
    return {"detail": "Recurso eliminado"}


# ====== NUEVO: Disponibilidad semanal por recurso ======

# GET /recursos/{recurso_id}/disponibilidad
@router.get("/{recurso_id}/disponibilidad", response_model=List[RecursoDisponibilidadRead])
def listar_disponibilidad_recurso(
    recurso_id: UUID,
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual),
):
    recurso = crud.crud_recurso.get(db, recurso_id)
    if recurso is None or recurso.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="Recurso no encontrado")
    return crud.crud_recurso_disponibilidad.list_by_recurso(db, recurso_id)


# PUT /recursos/{recurso_id}/disponibilidad
@router.put("/{recurso_id}/disponibilidad", response_model=List[RecursoDisponibilidadRead])
def upsert_disponibilidad_recurso(
    recurso_id: UUID,
    body: RecursoDisponibilidadUpsertRequest,
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual),
):
    recurso = crud.crud_recurso.get(db, recurso_id)
    if recurso is None or recurso.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="Recurso no encontrado")

    # Validación mínima de rangos por día habilitado
    for it in body.items:
        if it.habil:
            if it.hora_inicio is None or it.hora_fin is None:
                raise HTTPException(status_code=400, detail=f"Faltan horas en día {it.dia_semana}")
            if it.hora_fin <= it.hora_inicio:
                raise HTTPException(status_code=400, detail=f"Rango inválido en día {it.dia_semana}")

    return crud.crud_recurso_disponibilidad.upsert_bulk(
        db=db, empresa_id=empresa.id, recurso_id=recurso_id, items=body.items
    )

