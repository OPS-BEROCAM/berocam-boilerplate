# app/api/routes/disponibilidad.py

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from uuid import UUID
from datetime import datetime, timedelta, date, time
from typing import List, Optional

from pydantic import BaseModel

from app.api.deps import get_db, get_empresa_actual
from app import crud

from app.schemas.disponibilidad import (
    SolicitudDisponibilidad,
    DisponibilidadResponse,
    Slot,
)

router = APIRouter(prefix="/disponibilidad", tags=["disponibilidad"])


# Modelo ligero solo para la validación (duck typing):
# tiene los mismos campos que suele leer el validador, pero con orden_id opcional
class AsignacionParaValidar(BaseModel):
    zona_id: UUID
    tipo_servicio_id: UUID
    fecha: date
    hora_inicio: time
    duracion_total: int
    estado_validacion: str
    estado_confirmacion: str
    orden_id: Optional[UUID] = None


@router.get("/", response_model=DisponibilidadResponse)
def consultar_disponibilidad(
    q: SolicitudDisponibilidad = Depends(),
    db: Session = Depends(get_db),
    empresa=Depends(get_empresa_actual),
):
    """
    Consulta de disponibilidad:
    - Requiere: zona_id y fecha.
    - Y al menos uno de: tipo_servicio_id, duracion_minutos, orden_id.
    - Si viene orden_id, se deriva duración efectiva de la orden (servicio de mayor duración + buffer).
    """
    # 0) Reglas mínimas
    if not q.zona_id:
        raise HTTPException(status_code=400, detail="Debe indicar zona_id")
    if not q.fecha:
        raise HTTPException(status_code=400, detail="Debe indicar fecha")
    if not (q.tipo_servicio_id or q.duracion_minutos or q.orden_id):
        raise HTTPException(
            status_code=400,
            detail="Debe indicar tipo_servicio_id o duracion_minutos o orden_id",
        )

    # 1) Validar zona
    zona = crud.crud_zona_geografica.get(db, q.zona_id)
    if zona is None or zona.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="Zona no válida")

    # Variables que iremos resolviendo
    zona_id: UUID = q.zona_id
    tipo_servicio_id_repr: Optional[UUID] = q.tipo_servicio_id  # para la validación
    duracion_total: Optional[int] = None

    # 2) Si hay orden, derivar duración efectiva (servicio de mayor duración + buffer)
    if q.orden_id:
        orden = crud.crud_orden_servicio.get_by_id(db, q.orden_id, empresa.id)
        if not orden:
            raise HTTPException(status_code=404, detail="Orden no encontrada")

        # Si tu orden tiene zona asignada, úsala como preferente
        if getattr(orden, "zona_id", None):
            zona_id = orden.zona_id

        # Obtener servicios de la orden: asume relación `detalles` con campo `servicio_id`
        detalles = getattr(orden, "detalles", None)
        if not detalles:
            # Sin detalles, caemos a tipo_servicio_id o duracion_minutos
            pass
        else:
            duraciones: List[tuple[UUID, int]] = []
            for det in detalles:
                servicio_id = getattr(det, "servicio_id", None)
                if not servicio_id:
                    continue
                # 3) Requerimientos por servicio
                reqs = crud.crud_tipo_servicio_recurso.get_by_servicio(db, servicio_id)
                if not reqs:
                    continue
                dur = max(req.duracion + req.buffer for req in reqs)
                duraciones.append((servicio_id, dur))

            if duraciones:
                # Elegimos el servicio con mayor duración para representar la validación
                tipo_servicio_id_repr, duracion_total = max(
                    duraciones, key=lambda t: t[1]
                )

    # 4) Si no se pudo derivar de la orden:
    if duracion_total is None:
        if q.tipo_servicio_id:
            # Validar tipo de servicio
            tipo_servicio = crud.crud_servicio.get(db, q.tipo_servicio_id)
            if tipo_servicio is None or tipo_servicio.empresa_id != empresa.id:
                raise HTTPException(status_code=404, detail="Tipo de servicio no válido")

            # Requerimientos del tipo de servicio
            reqs = crud.crud_tipo_servicio_recurso.get_by_servicio(
                db, q.tipo_servicio_id
            )
            if not reqs and q.duracion_minutos is None:
                raise HTTPException(
                    status_code=400,
                    detail="Tipo de servicio sin requerimientos definidos",
                )

            if reqs:
                duracion_total = max(req.duracion + req.buffer for req in reqs)
            else:
                # sin requerimientos, usar duracion_minutos
                duracion_total = q.duracion_minutos

            tipo_servicio_id_repr = q.tipo_servicio_id

        elif q.duracion_minutos is not None:
            # Sólo con duración explícita (no hay tipo de servicio)
            duracion_total = q.duracion_minutos
            if duracion_total < 1:
                raise HTTPException(
                    status_code=400, detail="duracion_minutos debe ser >= 1"
                )
            # Si tu validador necesita un tipo_servicio_id para reglas,
            # puedes mapear a un tipo genérico o negar validación de reglas específicas.
            if not tipo_servicio_id_repr:
                # En escenarios sin tipo de servicio, podrías:
                # - usar un tipo "genérico" de tu catálogo, o
                # - saltarte reglas específicas (según tu diseño).
                pass
        else:
            # Nada con lo que derivar
            raise HTTPException(
                status_code=400,
                detail="No se pudo determinar la duración para la disponibilidad",
            )

    # 5) Generar bloques posibles dentro de la jornada laboral
    jornada_inicio_dt = datetime.combine(q.fecha, zona.jornada_inicio)
    jornada_fin_dt = datetime.combine(q.fecha, zona.jornada_fin)
    step = timedelta(minutes=15)
    bloque_duracion = timedelta(minutes=duracion_total)

    current_time = jornada_inicio_dt
    slots: List[Slot] = []

    while current_time + bloque_duracion <= jornada_fin_dt:
        hora_inicio = current_time.time()
        hora_fin = (current_time + bloque_duracion).time()

        # Construimos un objeto ligero para validar (no usamos ServicioAsignadoCreate aquí)
        if not tipo_servicio_id_repr:
            # Si llegamos sin tipo_servicio_id, validamos sólo capacidad temporal (o marcamos advertencia)
            estado = "valido"
        else:
            asignacion_simulada = AsignacionParaValidar(
                zona_id=zona_id,
                tipo_servicio_id=tipo_servicio_id_repr,
                fecha=q.fecha,
                hora_inicio=hora_inicio,
                duracion_total=duracion_total,
                estado_validacion="valido",       # temporal, el validador lo sobrescribe si aplica
                estado_confirmacion="pendiente",
                orden_id=q.orden_id,
            )

            estado = crud.crud_servicio_asignado.validar_asignacion(
                db=db,
                empresa_id=empresa.id,
                asignacion=asignacion_simulada,
                # Si tu validador admite ignorar una asignación existente (reagendar), pásalo:
                ignore_asignacion_id=getattr(q, "ignore_asignacion_id", None),
            )

        # Llenamos el slot; si tu validador devuelve motivos, puedes añadirlos aquí
        capacidad_ok = estado in ("valido", "advertencia")
        if capacidad_ok:
            slots.append(
                Slot(
                    hora_inicio=hora_inicio,
                    hora_fin=hora_fin,
                    capacidad_cumplida=True,
                    motivos=[] if estado == "valido" else [estado],
                )
            )

        current_time += step

    # 6) Elegir “mejor alternativa” (simple): la primera después de prefer_hora, si viene
    mejor: Optional[Slot] = None
    prefer = getattr(q, "prefer_hora", None)
    if slots:
        if prefer:
            after = [s for s in slots if s.hora_inicio >= prefer]
            mejor = after[0] if after else slots[0]
        else:
            mejor = slots[0]

    return DisponibilidadResponse(
        fecha=q.fecha,
        zona_id=zona_id,
        slots=slots,
        mejor_alternativa=mejor,
    )
