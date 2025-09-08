# app/api/routes/disponibilidad.py

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from uuid import UUID
from datetime import datetime, timedelta, date, time
from collections import defaultdict
from typing import List, Optional

from pydantic import BaseModel

from app.api.deps import get_db, get_empresa_actual
from app import crud

from app.schemas.disponibilidad import (
    SolicitudDisponibilidad,
    DisponibilidadResponse,
    Slot,
)

from app.services.horario_zona import horario_para_fecha

router = APIRouter(prefix="/disponibilidad", tags=["disponibilidad"])

STEP_MINUTES = 15  # tamaño de slot

# ---------------------------
# Helpers
# ---------------------------


def _ceil_to_step(dt: datetime, step_minutes: int) -> datetime:
    """Redondea dt hacia arriba al siguiente múltiplo de 'step_minutes'."""
    minute = (dt.minute // step_minutes) * step_minutes
    base = dt.replace(minute=minute, second=0, microsecond=0)
    if base < dt:
        base += timedelta(minutes=step_minutes)
    return base


def pick_best_slot(slots: List[Slot], prefer: Optional[time]) -> Optional[Slot]:
    """
    Devuelve el primer slot >= prefer (si viene), o el primero de la lista.
    """
    if not slots:
        return None
    if prefer:
        after = [s for s in slots if s.hora_inicio >= prefer]
        return after[0] if after else slots[0]
    return slots[0]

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
    - Requiere: zona_id y fecha.
    - Y al menos uno de: tipo_servicio_id, duracion_minutos, orden_id.
    - Si viene orden_id, la duración es la del servicio más largo de la orden (duración + buffer).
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
    zona_id: UUID = q.zona_id
    zona = crud.crud_zona_geografica.get(db, zona_id)
    if zona is None or zona.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="Zona no válida")

    # --- Duración y tipo-servicio "representativo" ---
    tipo_servicio_id_repr: Optional[UUID] = q.tipo_servicio_id  # para validar reglas
    duracion_total: Optional[int] = None

    # 2) Si hay orden, derivar duración efectiva (servicio de mayor duración + buffer)
    if q.orden_id:
        orden = crud.crud_orden_servicio.get_by_id(db, q.orden_id, empresa.id)
        if not orden:
            raise HTTPException(status_code=404, detail="Orden no encontrada")

        # Si la orden ya tiene zona, usarla como preferente
        if getattr(orden, "zona_id", None):
            zona_id = orden.zona_id
            zona = crud.crud_zona_geografica.get(db, zona_id)
            if zona is None or zona.empresa_id != empresa.id:
                raise HTTPException(status_code=404, detail="Zona de la orden no válida")
           
        detalles = getattr(orden, "detalles", None)
        if detalles:
            duraciones: List[tuple[UUID, int]] = []
            for det in detalles:
                servicio_id = getattr(det, "servicio_id", None)
                if not servicio_id:
                    continue
                reqs = crud.crud_tipo_servicio_recurso.get_by_servicio(db, servicio_id)
                if not reqs:
                    continue
                dur = max(req.duracion + req.buffer for req in reqs)
                duraciones.append((servicio_id, dur))
            if duraciones:
                tipo_servicio_id_repr, duracion_total = max(duraciones, key=lambda t: t[1])

    # 4) Si no se pudo derivar de la orden:
    if duracion_total is None:
        if q.tipo_servicio_id:
            tipo_servicio = crud.crud_servicio.get(db, q.tipo_servicio_id)
            if tipo_servicio is None or tipo_servicio.empresa_id != empresa.id:
                raise HTTPException(status_code=404, detail="Tipo de servicio no válido")

            reqs = crud.crud_tipo_servicio_recurso.get_by_servicio(db, q.tipo_servicio_id)
            if not reqs and q.duracion_minutos is None:
                raise HTTPException(
                    status_code=400,
                    detail="Tipo de servicio sin requerimientos definidos",
                )

            if reqs:
                duracion_total = max(req.duracion + req.buffer for req in reqs)
            else:
                duracion_total = q.duracion_minutos

            tipo_servicio_id_repr = q.tipo_servicio_id

        elif q.duracion_minutos is not None:
            duracion_total = q.duracion_minutos
            if duracion_total < 1:
                raise HTTPException(status_code=400, detail="duracion_minutos debe ser >= 1")
            # sin tipo de servicio: puedes aplicar reglas genéricas si procede
        else:
            raise HTTPException(
                status_code=400,
                detail="No se pudo determinar la duración para la disponibilidad",
            )

    # 5) Generar bloques posibles dentro de la jornada
    # --- Generación de slots: respeta jornada de la zona VIGENTE y evita horas pasadas en 'hoy' ---
    step = timedelta(minutes=STEP_MINUTES)
    bloque_duracion = timedelta(minutes=duracion_total)

    es_festivo = False #TODO: Integrar calendario de festivos cuando exista
    jornada = horario_para_fecha(zona, q.fecha, es_festivo=es_festivo)
              
    slots: List[Slot] = []
    
    if jornada:
        j_ini, j_fin = jornada
        if j_ini >= j_fin:
            # Jornada mal configurada → sin slots 
            jornada_inicio_dt = jornada_fin_dt = None
        else:
            jornada_inicio_dt = datetime.combine(q.fecha, j_ini)
            jornada_fin_dt = datetime.combine(q.fecha, j_fin)

            current_time = jornada_inicio_dt
            hoy = date.today()
            if q.fecha == hoy:
                now = datetime.now()
                if now < jornada_fin_dt:
                    current_time = max(current_time, _ceil_to_step(now, STEP_MINUTES))

            while current_time and (current_time + bloque_duracion <= jornada_fin_dt):
                hora_inicio = current_time.time()
                hora_fin = (current_time + bloque_duracion).time()

                if not tipo_servicio_id_repr:
                    estado = "valido"
                else:
                    asignacion_simulada = AsignacionParaValidar(
                        zona_id=zona_id,
                        tipo_servicio_id=tipo_servicio_id_repr,
                        fecha=q.fecha,
                        hora_inicio=hora_inicio,
                        duracion_total=duracion_total,
                        estado_validacion="valido",
                        estado_confirmacion="pendiente",
                        orden_id=q.orden_id,
                    )
                    estado = crud.crud_servicio_asignado.validar_asignacion(
                        db=db,
                        empresa_id=empresa.id,
                        asignacion=asignacion_simulada,
                        ignore_asignacion_id=q.ignore_asignacion_id,
                    )

                if estado in ("valido", "advertencia"):
                    slots.append(
                        Slot(
                            hora_inicio=hora_inicio,
                            hora_fin=hora_fin,
                            capacidad_cumplida=True,
                            motivos=[] if estado == "valido" else [estado],
                        )
                    )

                current_time += step


    # 6) Elegir “mejor alternativa” en el mismo día
    mejor = pick_best_slot(slots, q.prefer_hora)

    # 7) Si no hay huecos, intentar hasta ±7 días (primero delante, luego detrás)
    if mejor is None:
        max_days = 7  # ← una semana
        for offset in range(1, max_days + 1):
            for cand_date in (q.fecha + timedelta(days=offset), q.fecha - timedelta(days=offset)):
                # jornada del candidato (respeta sab/dom/festivo)
                jornada_cand = horario_para_fecha(zona, cand_date, es_festivo=False)
                if not jornada_cand:
                    continue
                j_ini, j_fin = jornada_cand
                if j_ini >= j_fin:
                    continue

                j_ini_dt = datetime.combine(cand_date, j_ini)
                j_fin_dt = datetime.combine(cand_date, j_fin)

                current_time = j_ini_dt
                slots_cand: List[Slot] = []

                while current_time + bloque_duracion <= j_fin_dt:
                    h_ini = current_time.time()
                    h_fin = (current_time + bloque_duracion).time()

                    if not tipo_servicio_id_repr:
                        estado = "valido"
                    else:
                        asignacion_simulada = AsignacionParaValidar(
                            zona_id=zona_id,
                            tipo_servicio_id=tipo_servicio_id_repr,
                            fecha=cand_date,
                            hora_inicio=h_ini,
                            duracion_total=duracion_total,
                            estado_validacion="valido",
                            estado_confirmacion="pendiente",
                            orden_id=q.orden_id,
                        )
                        estado = crud.crud_servicio_asignado.validar_asignacion(
                            db=db,
                            empresa_id=empresa.id,
                            asignacion=asignacion_simulada,
                            ignore_asignacion_id=q.ignore_asignacion_id,
                        )

                    if estado in ("valido", "advertencia"):
                        slots_cand.append(
                            Slot(
                                hora_inicio=h_ini,
                                hora_fin=h_fin,
                                capacidad_cumplida=True,
                                motivos=[] if estado == "valido" else [estado],
                            )
                        )
                    current_time += step

                mejor_cand = pick_best_slot(slots_cand, q.prefer_hora)
                if mejor_cand is not None:
                    return DisponibilidadResponse(
                        fecha=q.fecha,        
                        zona_id=zona_id,
                        slots=slots,          
                        mejor_alternativa=mejor_cand,  
                    )

    # 8) Respuesta normal (con o sin mejor_alternativa)
    return DisponibilidadResponse(
        fecha=q.fecha,
        zona_id=zona_id,
        slots=slots,
        mejor_alternativa=mejor,
    )
