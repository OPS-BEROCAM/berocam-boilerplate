# app/services/acceso_estado.py
from __future__ import annotations

from datetime import datetime, timedelta
from sqlalchemy.orm import Session

from app.models.acceso import Acceso, EstadoAcceso


def _now() -> datetime:
    # usa la misma referencia temporal que el resto de tu app
    return datetime.utcnow()


def compute_estado_temporal(acceso: Acceso, now: datetime | None = None) -> EstadoAcceso:
    """
    Calcula el estado 'pendiente/activo/expirado' en función de fecha/hora y márgenes.
    Cancelado manda sobre todo. El resto debe recalcularse siempre según la ventana
    temporal para que el acceso siga siendo válido durante todo el período autorizado.
    """
    now = now or _now()

    # cancelado siempre prevalece
    if acceso.estado == EstadoAcceso.cancelado:
        return acceso.estado

    margen_entrada = acceso.margen_entrada or 0
    margen_salida = acceso.margen_salida or 0

    ventana_inicio = acceso.fecha_hora_entrada - timedelta(minutes=margen_entrada)
    ventana_fin = acceso.fecha_hora_salida + timedelta(minutes=margen_salida)

    if now < ventana_inicio:
        return EstadoAcceso.pendiente
    if ventana_inicio <= now <= ventana_fin:
        return EstadoAcceso.activo
    return EstadoAcceso.expirado


def sync_estado_temporal(db: Session, acceso: Acceso, now: datetime | None = None) -> Acceso:
    """
    Recalcula el estado según el tiempo y, si cambia, lo persiste en BD.
    Devuelve el acceso refrescado.
    """
    nuevo = compute_estado_temporal(acceso, now=now)
    if nuevo != acceso.estado:
        acceso.estado = nuevo
        db.add(acceso)
        db.commit()
        db.refresh(acceso)
    return acceso
