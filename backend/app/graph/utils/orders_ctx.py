# app/g.py
from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from typing import Any, Optional, List, Dict

from sqlalchemy.orm import Session
from sqlalchemy import select, func, or_

# Modelos
from app.models.orden_servicio import OrdenServicio
from app.models.servicio_asignado import ServicioAsignado


def _first_attr(obj: Any, names: list[str]) -> Optional[Any]:
    for n in names:
        if hasattr(obj, n):
            return getattr(obj, n)
    return None


def _local_and_utc(fecha, hora, tz_local: ZoneInfo) -> tuple[datetime, datetime]:
    """
    Combina fecha+hora asumiendo que están guardadas en la TZ de la empresa,
    devolviendo (dt_local, dt_utc).
    """
    dt_local = datetime.combine(fecha, hora, tzinfo=tz_local)
    dt_utc = dt_local.astimezone(timezone.utc)
    return dt_local, dt_utc


def build_orders_ctx(
    db: Session,
    *,
    empresa_id: str,
    user_id: str,
    limit: int = 20,  # número MÁXIMO de órdenes (no de asignaciones)
) -> List[Dict[str, Any]]:
    """
    Devuelve una lista JSON con las ÓRDENES del usuario que tengan
    al menos UNA asignación NO VENCIDA (fecha+hora >= ahora).

    - Excluye órdenes canceladas (estado IN: cancelada/cancelado/canceled/cancelled).
    - Para cada orden se incluyen TODAS sus asignaciones futuras.
    - Ordenamos las órdenes por la PRIMERA (más próxima) asignación futura.
    - Dentro de cada orden, las asignaciones futuras van ordenadas por fecha/hora ascendente.
    """
    now = datetime.now(timezone.utc)

    # Filtro por estado: excluir canceladas si existe la columna
    estado_col = getattr(OrdenServicio, "estado", None) or getattr(OrdenServicio, "status", None)
    filtros = [
        OrdenServicio.empresa_id == empresa_id,
        OrdenServicio.user_id == user_id,
    ]
    if estado_col is not None:
        filtros.append(
            or_(
                estado_col.is_(None),
                func.lower(estado_col).notin_(["cancelada", "cancelado", "canceled", "cancelled"]),
            )
        )

    # TZ de la empresa para exponer horas locales
    try:
        from app.core.settings_from_db import SettingsFromDB
        tz_name = SettingsFromDB.get_empresa_timezone(db, empresa_id) if empresa_id else "UTC"
    except Exception:
        tz_name = "UTC"
    try:
        tz_local = ZoneInfo(tz_name)
    except Exception:
        tz_local = ZoneInfo("UTC")

    # Traemos (orden, asignación) y ordenamos por fecha/hora ascendente
    rows = (
        db.execute(
            select(OrdenServicio, ServicioAsignado)
            .join(ServicioAsignado, ServicioAsignado.orden_id == OrdenServicio.id)
            .where(*filtros)
            .order_by(ServicioAsignado.fecha.asc(), ServicioAsignado.hora_inicio.asc())
        )
        .all()
    )

    # Agrupamos asignaciones FUTURAS por orden
    grouped: dict[str, Dict[str, Any]] = {}

    for orden, asig in rows:
        if not getattr(asig, "fecha", None) or not getattr(asig, "hora_inicio", None):
            continue

        dt_local, dt_utc = _local_and_utc(asig.fecha, asig.hora_inicio, tz_local)
        if dt_utc < now:
            continue  # asignación vencida → fuera
        dt = dt_utc  # conservar variable usada más abajo

        oid = str(orden.id)
        if oid not in grouped:
            # Detalles/servicios de la orden (para mostrar en UI y validar update)
            detalles_list = []
            try:
                for det in getattr(orden, "detalles", []) or []:
                    servicio_nombre = getattr(getattr(det, "servicio", None), "nombre", None)
                    opcion_nombre = getattr(getattr(det, "opcion_servicio", None), "nombre", None)
                    detalles_list.append(
                        {
                            "detalle_id": str(getattr(det, "id", "") or ""),
                            "servicio_id": str(getattr(det, "servicio_id", "") or ""),
                            "servicio_nombre": servicio_nombre,
                            "opcion_servicio_id": str(getattr(det, "opcion_servicio_id", "") or ""),
                            "opcion_servicio_nombre": opcion_nombre,
                            "cantidad": getattr(det, "cantidad", None),
                            "precio_unitario": getattr(det, "precio_unitario", None),
                            "total": getattr(det, "total", None),
                            "descripcion": getattr(det, "descripcion", None),
                        }
                    )
            except Exception:
                detalles_list = []

        grouped[oid] = {
            "orden_id": oid,
            "codigo": str(getattr(orden, "codigo", "") or ""),
            "estado": str(_first_attr(orden, ["estado", "status"]) or ""),
            "cuenta_id": str(getattr(orden, "cuenta_id", "") or ""),
            "direccion_id": str(getattr(orden, "direccion_id", "") or ""),
            "responsable_recurso_id": str(getattr(orden, "responsable_recurso_id", "") or ""),
            # Bloque alineado con el schema de creación de orden (OrdenIn)
            "orden": {
                "metodo_pago": getattr(orden, "metodo_pago", None),
                "resumen": getattr(orden, "resumen", None),
                "observaciones": _first_attr(orden, ["observaciones", "notas", "descripcion"]) or "",
                "fecha": dt_local.date().isoformat(),
                "hora_inicio": dt_local.time().strftime("%H:%M:%S"),
                "zona": str(getattr(asig, "zona_id", "") or ""),
            },
            # Líneas de servicio en el mismo formato que usa la creación (DetalleServicioIn)
            "servicios_solicitados": [
                {
                    "servicio_id": d.get("servicio_id"),
                    "opcion_servicio_id": d.get("opcion_servicio_id"),
                    "cantidad": d.get("cantidad"),
                    "precio_unitario": d.get("precio_unitario"),
                    "total": d.get("total"),
                    "descripcion": d.get("descripcion"),
                }
                for d in detalles_list
            ],
            "_first_future_dt": dt,         # para ordenar órdenes por la primera futura
            "_future_count": 0,
        }

        # Actualiza “primera futura” si esta es más cercana
        if dt < grouped[oid]["_first_future_dt"]:
            grouped[oid]["_first_future_dt"] = dt
            grouped[oid]["orden"].update(
                {
                    "fecha": dt_local.date().isoformat(),
                    "hora_inicio": dt_local.time().strftime("%H:%M:%S"),
                    "zona": str(zona_id or ""),
                }
            )

        zona_id = getattr(asig, "zona_id", None)

        grouped[oid]["_future_count"] += 1

    # Nos quedamos solo con órdenes que tengan al menos una asignación futura
    items = []
    for data in grouped.values():
        if data.get("_future_count", 0) <= 0:
            continue
        # Exponemos además la más próxima (útil para ordenación o UI)
        data["proxima_programada_utc"] = data["_first_future_dt"].isoformat()
        data.pop("_first_future_dt", None)
        data.pop("_future_count", None)
        items.append(data)

    # Ordenamos las ÓRDENES por su próxima asignación futura
    items.sort(key=lambda x: x["proxima_programada_utc"])

    # Aplicamos límite de ÓRDENES
    if limit and limit > 0:
        items = items[:limit]

    return items
