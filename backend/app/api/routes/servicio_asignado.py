from fastapi import APIRouter, Depends, HTTPException, Query, Path
from sqlalchemy.orm import Session
from uuid import UUID
from typing import List
from datetime import datetime, timedelta, date
from urllib.parse import urlparse, parse_qs, unquote  

from app.schemas.servicio_asignado import (
    ServicioAsignadoCreate,
    ServicioAsignadoUpdate,
    ServicioAsignadoEstadoConfirmacionUpdate,
    ServicioAsignadoRead,
    EstadoValidacion,
    QRVerificationRequest,
    QRVerificationResponse,
)

from app.models.servicio_asignado import EstadoConfirmacion

from app.services.recurrencia import expandir_recurrencia_asignacion
from app.services.qr_utils import build_access_qr_value

from app.api.deps import get_db, get_empresa_actual
from app.crud.servicio import crud_servicio
from app import crud
from app.utils.logger import logger 
from app.core.config import settings

# Incluye {dominio} como parte de la ruta base
router = APIRouter(prefix="/asignaciones", tags=["asignaciones"])

QR_MARGIN_BEFORE_MINUTES = settings.QR_MARGIN_BEFORE_MINUTES  # 24 horas antes
QR_MARGIN_AFTER_MINUTES = settings.QR_MARGIN_AFTER_MINUTES    # 30 minutos después


# helper para normalizar lo escaneado

def _normalize_scanned_value(raw: str | None) -> str:
    """
    Normaliza el valor leído del QR o el valor esperado:
      - quita espacios
      - si es una URL, intenta extraer ?value=...
      - si no, se queda con la PRIMERA línea / PRIMERA palabra
    """
    if not raw:
        return ""
    s = str(raw).strip()

    logger.info("[QR] raw_scanned=%r", s)

    candidate = s

    # Si parece una URL, intentamos sacar el ?value=... o el path
    if "://" in s:
        try:
            parsed = urlparse(s)
            qs = parse_qs(parsed.query)
            if "value" in qs and qs["value"]:
                val = unquote(qs["value"][0])
                logger.info("[QR] parsed from query ?value= -> %r", val)
                candidate = val
            else:
                path_val = unquote(parsed.path.lstrip("/"))
                logger.info("[QR] parsed from path -> %r", path_val)
                candidate = path_val
        except Exception:
            # si falla, nos quedamos con s tal cual
            candidate = s

    candidate = candidate.strip()
    candidate = candidate.replace("\\n", "\n").replace("\\r", "\r")
    
    if "\n" in candidate or "\r" in candidate:
        candidate = candidate.splitlines()[0]
    if " " in candidate:
        candidate = candidate.split()[0]

    candidate = candidate.strip()
    logger.info("[QR] normalized -> %r", candidate)
    return candidate


# GET /{dominio}/asignaciones
@router.get("/", response_model=List[ServicioAsignadoRead])
def listar_asignaciones(
    fecha: date | None = Query(default=None),
    fecha_desde: date | None = Query(default=None),
    fecha_hasta: date | None = Query(default=None),

    zona_id: UUID | None = Query(default=None),
    tipo_servicio_id: UUID | None = Query(default=None),
    estado_confirmacion: EstadoConfirmacion | None = Query(default=None),

    limit: int | None = Query(default=None, ge=1, le=5000),
    offset: int = Query(default=0, ge=0),
    order: str = Query(default="hora_inicio_asc"),
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual),
):
    if order not in ("hora_inicio_asc", "hora_inicio_desc"):
        raise HTTPException(status_code=400, detail="order inválido")

    return crud.crud_servicio_asignado.get_multi_by_empresa_filtered(
        db,
        empresa.id,
        fecha=fecha,
        fecha_desde=fecha_desde,
        fecha_hasta=fecha_hasta,
        zona_id=zona_id,
        tipo_servicio_id=tipo_servicio_id,
        estado_confirmacion=estado_confirmacion,
        limit=limit,
        offset=offset,
        order=order,
    )


# GET /{dominio}/asignaciones/orden/{orden_id}
@router.get(
    "/orden/{orden_id}",
    response_model=List[ServicioAsignadoRead],
    summary="Listar asignaciones de una orden",
    operation_id="asignaciones_listar_por_orden",
)
def listar_asignaciones_por_orden(
    orden_id: UUID,
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual)
):
    """
    Devuelve las asignaciones asociadas a una orden concreta.
    Se filtra por empresa para evitar fugas cross-tenant.
    """
    asignaciones = crud.crud_servicio_asignado.get_all_by_orden(db, orden_id)
    return [a for a in asignaciones if a.empresa_id == empresa.id]

# POST /{dominio}/asignaciones
@router.post("/", response_model=ServicioAsignadoRead)
def crear_asignacion(
    asignacion_in: ServicioAsignadoCreate,
    forzar: bool = Query(default=False),
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual)
):
    zona = crud.crud_zona_geografica.get(db, asignacion_in.zona_id)
    if zona is None or zona.empresa_id != empresa.id:
        raise HTTPException(status_code=400, detail="Zona inválida")

    tipo_servicio = crud.crud_servicio.get(db, asignacion_in.tipo_servicio_id)
    if tipo_servicio is None or tipo_servicio.empresa_id != empresa.id:
        raise HTTPException(status_code=400, detail="Tipo de servicio inválido")

    estado_validacion = crud.crud_servicio_asignado.validar_asignacion(
        db=db,
        empresa_id=empresa.id,
        asignacion=asignacion_in
    )

    if estado_validacion == EstadoValidacion.conflicto and not forzar:
        raise HTTPException(
            status_code=409,
            detail="Asignación en conflicto. No se puede registrar sin forzar."
        )

    asignacion_final = asignacion_in.model_copy(update={"estado_validacion": estado_validacion})
    creada = crud.crud_servicio_asignado.create(db, obj_in=asignacion_final, empresa_id=empresa.id)
    
    # EXPANSIÓN por días si el servicio lo pide
    servicio = crud_servicio.get(db, asignacion_in.tipo_servicio_id)
    repetir_cada = int(getattr(servicio, "repetir_cada", 0) or 0)
    fecha_fin_servicio = getattr(servicio, "fecha_fin", None)

    if repetir_cada > 0:
        expandir_recurrencia_asignacion(
            db=db,
            empresa_id=empresa.id,
            base=asignacion_final,
            repetir_cada=repetir_cada,
            fecha_fin_servicio=fecha_fin_servicio,
            forzar=forzar,
        )

    return creada

# GET /{dominio}/asignaciones/{asignacion_id}
@router.get("/{asignacion_id}", response_model=ServicioAsignadoRead)
def obtener_asignacion(
    asignacion_id: UUID,
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual)
):
    asignacion = crud.crud_servicio_asignado.get(db, asignacion_id)
    if asignacion is None or asignacion.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="Asignación no encontrada")
    return asignacion

# PUT /{dominio}/asignaciones/{asignacion_id}
@router.put("/{asignacion_id}", response_model=ServicioAsignadoRead)
def actualizar_asignacion(
    asignacion_id: UUID,
    asignacion_in: ServicioAsignadoUpdate,
    forzar: bool = Query(default=False),
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual)
):
    asignacion = crud.crud_servicio_asignado.get_by_empresa(db, asignacion_id, empresa.id)
    if not asignacion:
      raise HTTPException(status_code=404, detail="Asignación no encontrada")


    asignacion_simulada = asignacion_in
    
    estado_validacion = crud.crud_servicio_asignado.validar_asignacion(
        db=db,
        empresa_id=empresa.id,
        asignacion=asignacion_simulada,
        ignore_asignacion_id=asignacion.id
    )

    if estado_validacion == EstadoValidacion.conflicto and not forzar:
        raise HTTPException(
            status_code=409,
            detail="Asignación en conflicto. No se puede actualizar sin forzar."
        )

    asignacion_actualizada = asignacion_in.model_copy(
    update={"estado_validacion": estado_validacion}
)
    return crud.crud_servicio_asignado.update(
        db, db_obj=asignacion, obj_in=asignacion_actualizada
    )

@router.patch("/{asignacion_id}/confirmacion", response_model=ServicioAsignadoRead)
def actualizar_estado_confirmacion_asignacion(
    asignacion_id: UUID,
    payload: ServicioAsignadoEstadoConfirmacionUpdate,
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual)
):
    asignacion = crud.crud_servicio_asignado.get_by_empresa(db, asignacion_id, empresa.id)
    if not asignacion:
        raise HTTPException(status_code=404, detail="Asignación no encontrada")

    # Solo cambiamos el estado de confirmación, sin revalidar agenda
    return crud.crud_servicio_asignado.update(
        db, db_obj=asignacion, obj_in={"estado_confirmacion": payload.estado_confirmacion}
    )
    
@router.post("/{asignacion_id}/qr-acceso", response_model=QRVerificationResponse)
def verificar_qr_acceso(
    asignacion_id: UUID,
    payload: QRVerificationRequest,
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual),
):
    # 1) Recuperar asignación
    asignacion = crud.crud_servicio_asignado.get_by_empresa(db, asignacion_id, empresa.id)
    if not asignacion:
        raise HTTPException(status_code=404, detail="Asignación no encontrada")

    # 2) Comprobar que hay orden asociada y tiene código
    if not asignacion.orden:
        raise HTTPException(status_code=400, detail="La asignación no tiene orden asociada")

    codigo_orden = asignacion.orden_codigo
    if not codigo_orden:
        raise HTTPException(status_code=400, detail="La orden asociada no tiene código definido")

    # 3) Valor de QR que esperamos leer
    expected_value = build_access_qr_value(empresa=empresa, orden=asignacion.orden)

    now = datetime.utcnow()
    service_start = datetime.combine(asignacion.fecha, asignacion.hora_inicio)
    service_end = service_start + timedelta(minutes=asignacion.duracion_total)

    window_start = service_start - timedelta(minutes=QR_MARGIN_BEFORE_MINUTES)
    window_end = service_end + timedelta(minutes=QR_MARGIN_AFTER_MINUTES)

    def build_response(ok: bool, reason: str | None) -> QRVerificationResponse:
        return QRVerificationResponse(
            ok=ok,
            reason=reason,
            expected_value=expected_value,
            asignacion_id=asignacion.id,
            qr_verified_at=asignacion.qr_verified_at,
        )

    # 4) Chequear ventana de tiempo
    if now < window_start or now > window_end:
        asignacion.qr_last_value = payload.scanned_value
        db.add(asignacion)
        db.commit()
        db.refresh(asignacion)
        return build_response(False, "Fuera del horario permitido para el servicio.")
    
    # 5) Comparar QR leído con el esperado (normalizados)
    expected_norm = _normalize_scanned_value(expected_value)
    scanned_norm = _normalize_scanned_value(payload.scanned_value)
    logger.info("[QR] expected=%r scanned_norm=%r", expected_norm, scanned_norm)

    if scanned_norm != expected_norm:
        asignacion.qr_last_value = payload.scanned_value
        db.add(asignacion)
        db.commit()
        db.refresh(asignacion)
        return build_response(False, "El QR leído no corresponde con esta ubicación.")

    # 6) Caso OK: solo registramos verificación
    asignacion.qr_last_value = payload.scanned_value
    asignacion.qr_verified_at = now

    db.add(asignacion)
    db.commit()
    db.refresh(asignacion)

    return build_response(True, None)
    
# DELETE /{dominio}/asignaciones/{asignacion_id}
@router.delete("/{asignacion_id}")
def eliminar_asignacion(
    asignacion_id: UUID,
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual)
):
    asignacion = crud.crud_servicio_asignado.get(db, asignacion_id)
    if asignacion is None or asignacion.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="Asignación no encontrada")

    crud.crud_servicio_asignado.remove(db, id=asignacion_id)
    return {"detail": "Asignación eliminada"}
