# app/api/routes/accesos_qr.py (ejemplo)
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from uuid import UUID
from pydantic import BaseModel

from app.api.deps import get_db, get_empresa_actual
from app.models.empresa import Empresa
from app.models.edificio import Edificio
from app.models.acceso import Acceso as AccesoModel, EstadoAcceso
from app.services.acceso_estado import sync_estado_temporal
from app import crud

router = APIRouter(prefix="/accesos", tags=["accesos"])


class AccesoQrPayload(BaseModel):
    empresa_id: UUID
    acceso_id: UUID


@router.post("/validar-qr")
def validar_qr(
    payload: AccesoQrPayload,
    db: Session = Depends(get_db),
    empresa: Empresa = Depends(get_empresa_actual),
):
    if empresa.id != payload.empresa_id:
        raise HTTPException(status_code=400, detail="QR de otra empresa")

    acceso: AccesoModel | None = crud.crud_acceso.get(db, payload.acceso_id, empresa.id)
    if not acceso:
        raise HTTPException(status_code=404, detail="Acceso no encontrado")

    acceso = sync_estado_temporal(db, acceso)

    if acceso.estado == EstadoAcceso.cancelado:
        raise HTTPException(status_code=400, detail="Acceso cancelado")
    if acceso.estado == EstadoAcceso.expirado:
        raise HTTPException(status_code=400, detail="Acceso expirado")
    if acceso.estado == EstadoAcceso.consumido:
        raise HTTPException(status_code=400, detail="Acceso ya utilizado")

    if acceso.estado != EstadoAcceso.activo:
        raise HTTPException(status_code=400, detail=f"Acceso no válido ahora (estado={acceso.estado})")

    # 🔎 Obtenemos nombre (y descripción) del edificio
    edificio = (
        db.query(Edificio)
        .filter(Edificio.empresa_id == empresa.id, Edificio.id == acceso.edificio_id)
        .first()
    )
    if edificio:
        base = (edificio.nombre or "").strip() or str(edificio.id)
        desc = (edificio.descripcion or "").strip()
        edificio_label = f"{base} - {desc}" if desc else base
    else:
        edificio_label = str(acceso.edificio_id)

    # ✅ marcar como consumido
    acceso.estado = EstadoAcceso.consumido
    db.add(acceso)
    db.commit()
    db.refresh(acceso)

    return {
        "ok": True,
        "estado": acceso.estado,
        "nombre": acceso.nombre_completo,
        "edificio": edificio_label,  # 👈 aquí ya va nombre (y descripción)
    }
