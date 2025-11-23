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
from app.models.direccion_cliente import DireccionCliente
from app.models.cliente import Cliente
from app.schemas.cuota import (
    CuotaCreate,
    CuotaUpdate,
    CuotaRead,
    EstadoCuota,
    TipoPagoCuota,
)
from app.models.cuota import CuotaComunidad
from app import crud

router = APIRouter(prefix="/cuotas", tags=["cuotas"])


# ===== Helpers internos =====

def _format_direccion_label(d: Optional[DireccionCliente]) -> str:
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


def _format_cliente_nombre(cliente: Optional[Cliente]) -> str:
    """
    Nombre + primer apellido (como en el front).
    """
    if not cliente:
        return ""
    nombre = (cliente.nombre or "").strip()
    ap1 = (cliente.apellido_1 or "").strip()
    full = " ".join(p for p in [nombre, ap1] if p)
    return full or nombre or ap1 or ""


def _to_read_dto(cuota: CuotaComunidad) -> CuotaRead:
    """
    Convierte el modelo SQLAlchemy a CuotaRead y rellena los campos derivados
    (direccion_label, propietario_*).
    """
    out = CuotaRead.model_validate(cuota)

    d = cuota.direccion
    c = cuota.cliente

    out.direccion_label = _format_direccion_label(d) if d else None

    if c:
        out.propietario_nombre = _format_cliente_nombre(c)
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
    cliente_id: Optional[UUID] = Query(None),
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
    - cliente
    - año/mes
    - estado de pago
    - búsqueda por texto (propietario, dirección, etc.)
    """
    cuotas = crud.crud_cuota.search(
        db,
        empresa_id=empresa.id,
        direccion_id=direccion_id,
        cliente_id=cliente_id,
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
    return res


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
        db.query(DireccionCliente)
        .filter(
            DireccionCliente.id == cuota_in.direccion_id,
            DireccionCliente.empresa_id == empresa.id,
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

    # Validar que el cliente pertenece a la empresa
    cliente = (
        db.query(Cliente)
        .filter(
            Cliente.id == cuota_in.cliente_id,
            Cliente.empresa_id == empresa.id,
        )
        .first()
    )
    if not cliente:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=[{
                "loc": ["body", "cliente_id"],
                "msg": "El propietario/cliente no pertenece a la empresa actual o no existe.",
                "type": "value_error",
            }],
        )

    # (Opcional) podrías comprobar coherencia dirección-cliente:
    # if direccion.cliente_id != cliente.id: ...

    cuota = crud.crud_cuota.create(
        db,
        empresa_id=empresa.id,
        obj_in=cuota_in,
    )

    return _to_read_dto(cuota)


@router.get("/{cuota_id}", response_model=CuotaRead)
def obtener_cuota(
    cuota_id: UUID,
    db: Session = Depends(get_db),
    empresa: Empresa = Depends(get_empresa_actual),
):
    cuota = crud.crud_cuota.get(db, cuota_id, empresa.id)
    if not cuota:
        raise HTTPException(status_code=404, detail="Cuota no encontrada")

    return _to_read_dto(cuota)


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

    # Si se quiere cambiar direccion/cliente, validamos que pertenezcan a la empresa
    data = cuota_in.model_dump(exclude_unset=True)

    if "direccion_id" in data and data["direccion_id"] is not None:
        nueva_dir = (
            db.query(DireccionCliente)
            .filter(
                DireccionCliente.id == data["direccion_id"],
                DireccionCliente.empresa_id == empresa.id,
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

    if "cliente_id" in data and data["cliente_id"] is not None:
        nuevo_cli = (
            db.query(Cliente)
            .filter(
                Cliente.id == data["cliente_id"],
                Cliente.empresa_id == empresa.id,
            )
            .first()
        )
        if not nuevo_cli:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=[{
                    "loc": ["body", "cliente_id"],
                    "msg": "El nuevo propietario/cliente no pertenece a la empresa actual o no existe.",
                    "type": "value_error",
                }],
            )

    cuota = crud.crud_cuota.update(
        db,
        cuota=cuota,
        obj_in=cuota_in,
    )
    return _to_read_dto(cuota)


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

    return _to_read_dto(cuota)
