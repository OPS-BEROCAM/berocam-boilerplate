from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.acceso import Acceso


def build_access_ctx(
    db: Session,
    *,
    empresa_id: str | UUID,
    user_id: str | UUID | None,
    limit: int = 20,
) -> List[Dict[str, Any]]:
    """
    Devuelve una lista JSON con accesos "vivos" visibles para el usuario.
    Estrategia:
      1) Accesos de la empresa creados por el usuario (si hay user_id) con estado activo/pendiente y salida futura.
      2) Si no hay resultados, mismo filtro pero sin restringir por created_by (empresa completa).
      3) Si sigue vacío, fallback a últimos no cancelados (aunque estén expirados) de la empresa.
    """
    try:
        emp_uuid = UUID(str(empresa_id))
    except Exception:
        return []

    base_q = db.query(Acceso).filter(Acceso.empresa_id == emp_uuid)

    # Helper para limitar y ordenar
    def _fetch(q):
        return (
            q.order_by(Acceso.fecha_hora_entrada.asc())
            .limit(max(1, min(limit or 20, 100)))
            .all()
        )

    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)

    # 1) accesos vivos creados por el usuario
    accesos: list = []
    if user_id:
        try:
            usr_uuid = UUID(str(user_id))
            accesos = _fetch(
                base_q.filter(
                    Acceso.created_by_id == usr_uuid,
                    Acceso.estado != "cancelado",
                    # consideramos vivo si está activo/pendiente o la salida es futura
                    (
                        (Acceso.estado.in_(["activo", "pendiente"]))
                        | (Acceso.fecha_hora_salida >= now_utc)
                    ),
                )
            )
        except Exception:
            # si user_id no es válido, devolvemos lista vacía
            accesos = []

    # 2) si vacío, últimos no cancelados del usuario (aunque estén expirados)
    if not accesos and user_id:
        try:
            usr_uuid = UUID(str(user_id))
            accesos = (
                base_q.filter(
                    Acceso.created_by_id == usr_uuid,
                    Acceso.estado != "cancelado",
                )
                .order_by(Acceso.created_at.desc())
                .limit(max(1, min(limit or 20, 100)))
                .all()
            )
        except Exception:
            accesos = []

    items: List[Dict[str, Any]] = []
    for a in accesos:
        estado = getattr(a, "estado", None)
        items.append(
            {
                "id": str(a.id),
                "acceso_id": str(a.id),
                "access_id": str(a.id),
                "empresa_id": str(a.empresa_id) if getattr(a, "empresa_id", None) else None,
                "created_by_id": str(a.created_by_id) if getattr(a, "created_by_id", None) else None,
                "managed_by_id": str(a.managed_by_id) if getattr(a, "managed_by_id", None) else None,
                "nombre_completo": getattr(a, "nombre_completo", None),
                "email": getattr(a, "email", None),
                "telefono": getattr(a, "telefono", None),
                "numero_documento": getattr(a, "numero_documento", None),
                "enviar_autorizado": getattr(a, "enviar_autorizado", None),
                "matricula_vehiculo": getattr(a, "matricula_vehiculo", None),
                "num_acompanantes": getattr(a, "num_acompanantes", None),
                "margen_entrada": getattr(a, "margen_entrada", None),
                "margen_salida": getattr(a, "margen_salida", None),
                "estado": str(estado.value if hasattr(estado, "value") else estado or ""),
                "direccion_id": str(a.direccion_id) if getattr(a, "direccion_id", None) else None,
                "edificio_id": str(a.edificio_id) if getattr(a, "edificio_id", None) else None,
                "created_at": getattr(a, "created_at", None).isoformat() if getattr(a, "created_at", None) else None,
                "modified_at": getattr(a, "modified_at", None).isoformat() if getattr(a, "modified_at", None) else None,
                "fecha_hora_entrada": getattr(a, "fecha_hora_entrada", None).isoformat() if getattr(a, "fecha_hora_entrada", None) else None,
                "fecha_hora_salida": getattr(a, "fecha_hora_salida", None).isoformat() if getattr(a, "fecha_hora_salida", None) else None,
            }
        )

    return items
