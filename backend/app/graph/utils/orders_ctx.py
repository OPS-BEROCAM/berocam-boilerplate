# app/g.py
from __future__ import annotations

from datetime import datetime, timezone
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


def _combine_utc(fecha, hora) -> datetime:
    # Asumimos fechas/horas almacenadas como UTC (naive). Ajusta si tu BBDD usa otra TZ.
    return datetime.combine(fecha, hora).replace(tzinfo=timezone.utc)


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

        dt = _combine_utc(asig.fecha, asig.hora_inicio)
        if dt < now:
            continue  # asignación vencida → fuera

        oid = str(orden.id)
        if oid not in grouped:
            # Detalles/servicios de la orden (para mostrar en UI y validar update)
            detalles_list = []
            try:
                for det in getattr(orden, "detalles", []) or []:
                    detalles_list.append(
                        {
                            "detalle_id": str(getattr(det, "id", "") or ""),
                            "servicio_id": str(getattr(det, "servicio_id", "") or ""),
                            "opcion_servicio_id": str(getattr(det, "opcion_servicio_id", "") or ""),
                            "cantidad": getattr(det, "cantidad", None),
                            "precio_unitario": getattr(det, "precio_unitario", None),
                            "total": getattr(det, "total", None),
                            "descripcion": getattr(det, "descripcion", None),
                        }
                    )
            except Exception:
                detalles_list = []

            grouped[oid] = {
                "id_orden": oid,
                "orden_id": oid,  # alias
                "order_id": oid,  # alias
                "codigo": str(getattr(orden, "codigo", "") or ""),
                "estado": str(_first_attr(orden, ["estado", "status"]) or ""),
                "metodo_pago": getattr(orden, "metodo_pago", None),
                "resumen": getattr(orden, "resumen", None),
                "observaciones": _first_attr(orden, ["observaciones", "notas", "descripcion"]) or "",
                "cuenta_id": str(getattr(orden, "cuenta_id", "") or ""),
                "direccion_id": str(getattr(orden, "direccion_id", "") or ""),
                "responsable_recurso_id": str(getattr(orden, "responsable_recurso_id", "") or ""),
                "detalles": detalles_list,
                "servicios_asignados": [],      # se rellenará más abajo
                "_first_future_dt": dt,         # para ordenar órdenes por la primera futura
            }

        # Actualiza “primera futura” si esta es más cercana
        if dt < grouped[oid]["_first_future_dt"]:
            grouped[oid]["_first_future_dt"] = dt

        zona_id = getattr(asig, "zona_id", None)

        grouped[oid]["servicios_asignados"].append({
            "id": str(getattr(asig, "id", "")),
            "fecha": str(asig.fecha),                                  # YYYY-MM-DD
            "hora_inicio": str(getattr(asig, "hora_inicio", ""))[:8],  # HH:MM:SS
            "duracion_total": int(getattr(asig, "duracion_total", 0) or 0),
            "zona_id": str(zona_id or ""),
            "tipo_servicio_id": str(getattr(asig, "tipo_servicio_id", "") or ""),
            "estado_confirmacion": str(getattr(asig, "estado_confirmacion", "") or ""),
            "programada_utc": dt.isoformat(),
        })

    # Nos quedamos solo con órdenes que tengan al menos una asignación futura
    items = []
    for data in grouped.values():
        if not data["servicios_asignados"]:
            continue
        # Ordenar las asignaciones futuras por fecha/hora ascendente
        data["servicios_asignados"].sort(key=lambda x: x["programada_utc"])
        # Exponemos además la más próxima (útil para ordenación o UI)
        data["proxima_programada_utc"] = data["_first_future_dt"].isoformat()
        data.pop("_first_future_dt", None)
        items.append(data)

    # Ordenamos las ÓRDENES por su próxima asignación futura
    items.sort(key=lambda x: x["proxima_programada_utc"])

    # Aplicamos límite de ÓRDENES
    if limit and limit > 0:
        items = items[:limit]

    return items
