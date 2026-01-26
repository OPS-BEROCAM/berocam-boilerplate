# app/services/orden_duracion.py
from __future__ import annotations

from typing import Optional, Sequence, Tuple
from uuid import UUID

from sqlalchemy.orm import Session

from app.crud import crud_tipo_servicio_recurso


def calcular_duracion_orden_por_opcion_o_servicio(
    db: Session,
    detalles: Sequence[object],
) -> Tuple[int, Optional[UUID], Optional[UUID]]:
    """
    Calcula la duracion total (duracion + buffer) tomando, para cada linea,
    los requisitos de la opcion elegida (si existe), y si no, los del tipo de servicio.
    Devuelve (max_duracion, servicio_id_que_manda, opcion_id_que_manda).
    """
    max_duracion = 0
    base_servicio_id: Optional[UUID] = None
    base_opcion_id: Optional[UUID] = None

    get_by_opcion = getattr(crud_tipo_servicio_recurso, "get_by_opcion", None)

    for det in detalles or []:
        servicio_id: Optional[UUID] = getattr(det, "servicio_id", None)
        opcion_id: Optional[UUID] = getattr(det, "opcion_servicio_id", None)

        reqs = []
        if opcion_id and callable(get_by_opcion):
            # Preferir requisitos por opcion, si el CRUD lo soporta
            reqs = get_by_opcion(db, opcion_id)

        if not reqs and servicio_id:
            # Fallback: requisitos por tipo de servicio
            reqs = crud_tipo_servicio_recurso.get_by_servicio(db, servicio_id)

        dur_local = 0
        for r in reqs or []:
            d = int(getattr(r, "duracion", 0) or 0)
            b = int(getattr(r, "buffer", 0) or 0)
            if d + b > dur_local:
                dur_local = d + b

        if dur_local > max_duracion:
            max_duracion = dur_local
            base_servicio_id = servicio_id
            base_opcion_id = opcion_id

    return max(max_duracion, 0), base_servicio_id, base_opcion_id
