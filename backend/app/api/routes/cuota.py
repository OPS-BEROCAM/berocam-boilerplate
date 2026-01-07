# app/api/routes/cuotas.py
from __future__ import annotations

from typing import List, Optional
from uuid import UUID
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_empresa_actual, get_current_user
from app.models.empresa import Empresa
from app.models.user import User
from app.models.direccion import Direccion
from app.models.cuenta import Cuenta
from app.schemas.cuota import (
    CuotaCreate,
    CuotaUpdate,
    CuotaRead,
    EstadoCuota,
    TipoPagoCuota,
)
from app.models.cuota import CuotaComunidad
from app import crud
from app.core.settings_from_db import SettingsFromDB
from app.utils.datetime_tz import convert_datetimes

router = APIRouter(prefix="/cuotas", tags=["cuotas"])


# ===== Helpers internos =====

def _format_direccion_label(d: Optional[Direccion]) -> str:
    """
    Devuelve un texto similar al formatDireccion del front:
    "calle num, referencia, sector, poblacion, provincia, CP"
    o bien la etiqueta si no hay datos, o "—" como último recurso.
    """
    if not d:
        return "—"

    calle_parts: List[str] = []
    if d.calle:
        calle_parts.append(d.calle)
    if d.numero_calle is not None and d.numero_calle != 0:
        calle_parts.append(str(d.numero_calle))

    calle_num = " ".join(calle_parts).strip()

    other_parts = [
        d.referencia or "",
        d.sector or "",
        d.poblacion or "",
        d.provincia or "",
        d.codigo_postal or "",
    ]
    other_parts = [p.strip() for p in other_parts if p and p.strip()]

    parts: List[str] = []
    if calle_num:
        parts.append(calle_num)
    parts.extend(other_parts)

    if parts:
        return ", ".join(parts)

    etiqueta = (d.etiqueta or "").strip()
    return etiqueta or "—"


def _format_cuenta_nombre(cuenta: Optional[Cuenta]) -> str:
    """
    Nombre + primer apellido (como en el front).
    """
    if not cuenta:
        return ""
    nombre = (cuenta.nombre or "").strip()
    ap1 = (cuenta.apellido_1 or "").strip()
    full = " ".join(p for p in [nombre, ap1] if p)
    return full or nombre or ap1 or ""


def _to_read_dto(cuota: CuotaComunidad) -> CuotaRead:
    """
    Convierte el modelo SQLAlchemy a CuotaRead y rellena los campos derivados
    (direccion_label, propietario_*).
    """
    out = CuotaRead.model_validate(cuota)

    d = cuota.direccion
    c = cuota.cuenta

    out.direccion_label = _format_direccion_label(d) if d else None

    if c:
        out.propietario_nombre = _format_cuenta_nombre(c)
        out.propietario_email = getattr(c, "email", None)
        out.propietario_telefono = getattr(c, "telefono", None)

    return out


# ====== Schemas auxiliares para endpoints específicos ======

class MarcarPagadaPayload(BaseModel):
    fecha_pago: Optional[date] = None
    tipo_pago: Optional[TipoPagoCuota] = None


# ====== Endpoints ======

@router.get("/", response_model=List[CuotaRead])
def buscar_cuotas(
    db: Session = Depends(get_db),
    empresa: Empresa = Depends(get_empresa_actual),
    direccion_id: Optional[UUID] = Query(None),
    cuenta_id: Optional[UUID] = Query(None),
    anio: Optional[int] = Query(None),
    mes: Optional[int] = Query(None),
    estado_pago: Optional[EstadoCuota] = Query(None),
    q: Optional[str] = Query(None),
    limit: int = Query(200, ge=1, le=1000),
    offset: int = Query(0, ge=0),
):
    """
    Lista cuotas de comunidad con filtros:
    - dirección
    - cuenta
    - año/mes
    - estado de pago
    - búsqueda por texto (propietario, dirección, etc.)
    """
    tz = SettingsFromDB.get_empresa_timezone(db, empresa.id)
    cuotas = crud.crud_cuota.search(
        db,
        empresa_id=empresa.id,
        direccion_id=direccion_id,
        cuenta_id=cuenta_id,
        anio=anio,
        mes=mes,
        estado_pago=estado_pago,
        q=q,
        limit=limit,
        offset=offset,
    )

    res: List[CuotaRead] = []
    for c in cuotas:
        res.append(_to_read_dto(c))
    return convert_datetimes(res, tz)


@router.post("/", response_model=CuotaRead, status_code=status.HTTP_201_CREATED)
def crear_cuota(
    cuota_in: CuotaCreate,
    db: Session = Depends(get_db),
    empresa: Empresa = Depends(get_empresa_actual),
    user: User = Depends(get_current_user),  # por si quieres auditar en el futuro
):
    """
    Crea una nueva cuota de comunidad para una dirección/propietario/mes.
    """
    # Validar que la dirección pertenece a la empresa
    direccion = (
        db.query(Direccion)
        .filter(
            Direccion.id == cuota_in.direccion_id,
            Direccion.empresa_id == empresa.id,
        )
        .first()
    )
    if not direccion:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=[{
                "loc": ["body", "direccion_id"],
                "msg": "La dirección no pertenece a la empresa actual o no existe.",
                "type": "value_error",
            }],
        )

    # Validar que la cuenta pertenece a la empresa
    cuenta = (
        db.query(Cuenta)
        .filter(
            Cuenta.id == cuota_in.cuenta_id,
            Cuenta.empresa_id == empresa.id,
        )
        .first()
    )
    if not cuenta:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=[{
                "loc": ["body", "cuenta_id"],
                "msg": "El propietario no pertenece a la empresa actual o no existe.",
                "type": "value_error",
            }],
        )

    # (Opcional) podrías comprobar coherencia dirección-cuenta:
    cuota = crud.crud_cuota.create(
        db,
        empresa_id=empresa.id,
        obj_in=cuota_in,
    )

    tz = SettingsFromDB.get_empresa_timezone(db, empresa.id)
    return convert_datetimes(_to_read_dto(cuota), tz)


@router.get("/{cuota_id}", response_model=CuotaRead)
def obtener_cuota(
    cuota_id: UUID,
    db: Session = Depends(get_db),
    empresa: Empresa = Depends(get_empresa_actual),
):
    cuota = crud.crud_cuota.get(db, cuota_id, empresa.id)
    if not cuota:
        raise HTTPException(status_code=404, detail="Cuota no encontrada")

    tz = SettingsFromDB.get_empresa_timezone(db, empresa.id)
    return convert_datetimes(_to_read_dto(cuota), tz)


@router.patch("/{cuota_id}", response_model=CuotaRead)
def actualizar_cuota(
    cuota_id: UUID,
    cuota_in: CuotaUpdate,
    db: Session = Depends(get_db),
    empresa: Empresa = Depends(get_empresa_actual),
    user: User = Depends(get_current_user),
):
    cuota = crud.crud_cuota.get(db, cuota_id, empresa.id)
    if not cuota:
        raise HTTPException(status_code=404, detail="Cuota no encontrada")

    # Si se quiere cambiar direccion/cuenta, validamos que pertenezcan a la empresa
    data = cuota_in.model_dump(exclude_unset=True)

    if "direccion_id" in data and data["direccion_id"] is not None:
        nueva_dir = (
            db.query(Direccion)
            .filter(
                Direccion.id == data["direccion_id"],
                Direccion.empresa_id == empresa.id,
            )
            .first()
        )
        if not nueva_dir:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=[{
                    "loc": ["body", "direccion_id"],
                    "msg": "La nueva dirección no pertenece a la empresa actual o no existe.",
                    "type": "value_error",
                }],
            )

    if "cuenta_id" in data and data["cuenta_id"] is not None:
        nueva_cuenta = (
            db.query(Cuenta)
            .filter(
                Cuenta.id == data["cuenta_id"],
                Cuenta.empresa_id == empresa.id,
            )
            .first()
        )
        if not nueva_cuenta:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=[{
                    "loc": ["body", "cuenta_id"],
                    "msg": "El nuevo propietario no pertenece a la empresa actual o no existe.",
                    "type": "value_error",
                }],
            )

    cuota = crud.crud_cuota.update(
        db,
        cuota=cuota,
        obj_in=cuota_in,
    )
    tz = SettingsFromDB.get_empresa_timezone(db, empresa.id)
    return convert_datetimes(_to_read_dto(cuota), tz)


@router.post("/{cuota_id}/marcar-pagada", response_model=CuotaRead)
def marcar_cuota_pagada(
    cuota_id: UUID,
    payload: MarcarPagadaPayload,
    db: Session = Depends(get_db),
    empresa: Empresa = Depends(get_empresa_actual),
    user: User = Depends(get_current_user),
):
    """
    Marca una cuota como pagada.
    Si no se indica fecha_pago, se usa la fecha de hoy.
    """
    cuota = crud.crud_cuota.get(db, cuota_id, empresa.id)
    if not cuota:
        raise HTTPException(status_code=404, detail="Cuota no encontrada")

    fecha_pago = payload.fecha_pago or date.today()

    cuota = crud.crud_cuota.marcar_pagada(
        db,
        cuota=cuota,
        fecha_pago=fecha_pago,
        tipo_pago=payload.tipo_pago,
    )

    tz = SettingsFromDB.get_empresa_timezone(db, empresa.id)
    return convert_datetimes(_to_read_dto(cuota), tz)
