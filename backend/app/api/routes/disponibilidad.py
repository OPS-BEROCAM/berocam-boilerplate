# app/api/routes/disponibilidad.py

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from uuid import UUID
from datetime import datetime, timedelta, date, time
from typing import List, Optional, Tuple, Any, Dict

from pydantic import BaseModel

from app.api.deps import get_db, get_empresa_actual
from app import crud
from app.schemas.disponibilidad import (
    SolicitudDisponibilidad,
    DisponibilidadResponse,
    Slot,
)
from app.services.horario_zona import horario_para_fecha
from app.models.opcion_servicio import OpcionServicio
from app.models.tipo_servicio_recurso import TipoServicioRecurso
import time as time_module
import logging

logger = logging.getLogger(__name__)


router = APIRouter(prefix="/disponibilidad", tags=["disponibilidad"])

STEP_MINUTES = 15  # tamaño de slot

# ---------------------------
# Caches simples en memoria
# ---------------------------

# Cache de requisitos por servicio/opción
_REQS_CACHE_SERVICIO: Dict[UUID, List[TipoServicioRecurso]] = {}
_REQS_CACHE_OPCION: Dict[UUID, List[TipoServicioRecurso]] = {}

# Flag para precarga global de todos los requisitos
_REQUISITOS_GLOBAL_PRECARGADOS: bool = False

# Cache de zona por id (para evitar query por petición)
_ZONA_CACHE: Dict[UUID, Any] = {}

# Cache de empresa de servicio (servicio_id -> empresa_id)
_SERVICIO_EMPRESA_CACHE: Dict[UUID, UUID] = {}

# Cache de servicio dueño de una opción (opcion_id -> servicio_id)
_OPCION_SERVICIO_CACHE: Dict[UUID, UUID] = {}

# Cache de "este servicio tiene opciones" (servicio_id -> bool)
_SERVICIO_TIENE_OPCIONES_CACHE: Dict[UUID, bool] = {}


def _preload_requisitos_global(db: Session) -> None:
    """
    Precarga TODOS los TipoServicioRecurso de la base de datos
    (join con OpcionServicio) y rellena las cachés por servicio y por opción.

    Se ejecuta solo una vez por proceso (_REQUISITOS_GLOBAL_PRECARGADOS).
    """
    global _REQUISITOS_GLOBAL_PRECARGADOS
    if _REQUISITOS_GLOBAL_PRECARGADOS:
        return

    try:
        # Traemos todas las filas de requisitos junto con el servicio dueño
        rows = (
            db.query(TipoServicioRecurso, OpcionServicio.servicio_id)
            .join(OpcionServicio, TipoServicioRecurso.opcion_servicio_id == OpcionServicio.id)
            .all()
        )
    except Exception:
        # Si algo falla, no rompemos la petición; simplemente no precargamos
        return

    for req, servicio_id in rows:
        _REQS_CACHE_OPCION.setdefault(req.opcion_servicio_id, []).append(req)
        _REQS_CACHE_SERVICIO.setdefault(servicio_id, []).append(req)

    _REQUISITOS_GLOBAL_PRECARGADOS = True


def _get_reqs_por_servicio(db: Session, servicio_id: UUID) -> List[TipoServicioRecurso]:
    """
    Devuelve la lista de TipoServicioRecurso para un servicio,
    usando una caché en memoria (por proceso) para evitar queries repetidas.
    """
    reqs = _REQS_CACHE_SERVICIO.get(servicio_id)
    if reqs is not None:
        return reqs

    # Fallback: por si por lo que sea no se precargó bien
    reqs = crud.crud_tipo_servicio_recurso.get_by_servicio(db, servicio_id)
    _REQS_CACHE_SERVICIO[servicio_id] = reqs
    return reqs


def _get_reqs_por_opcion(db: Session, opcion_id: UUID) -> List[TipoServicioRecurso]:
    """
    Devuelve la lista de TipoServicioRecurso para una opción,
    usando una caché en memoria (por proceso) para evitar queries repetidas.
    """
    reqs = _REQS_CACHE_OPCION.get(opcion_id)
    if reqs is not None:
        return reqs

    # Fallback: por si por lo que sea no se precargó bien
    reqs = crud.crud_tipo_servicio_recurso.get_by_opcion(db, opcion_id)
    _REQS_CACHE_OPCION[opcion_id] = reqs
    return reqs


def _get_zona_cached(db: Session, zona_id: UUID) -> Any:
    """
    Devuelve la zona desde caché en memoria si existe,
    si no, la recupera de BD y la cachea.
    """
    zona = _ZONA_CACHE.get(zona_id)
    if zona is not None:
        return zona

    zona = crud.crud_zona_geografica.get(db, zona_id)
    if zona is not None:
        _ZONA_CACHE[zona_id] = zona
    return zona


def _get_servicio_empresa_cached(db: Session, servicio_id: UUID) -> Optional[UUID]:
    """
    Devuelve empresa_id del servicio usando caché.
    """
    if servicio_id in _SERVICIO_EMPRESA_CACHE:
        return _SERVICIO_EMPRESA_CACHE[servicio_id]

    servicio = crud.crud_servicio.get(db, servicio_id)
    if not servicio:
        return None
    empresa_id = servicio.empresa_id
    _SERVICIO_EMPRESA_CACHE[servicio_id] = empresa_id
    return empresa_id


def _get_opcion_servicio_id_cached(db: Session, opcion_id: UUID) -> Optional[UUID]:
    """
    Devuelve el servicio_id dueño de una opción usando caché.
    """
    if opcion_id in _OPCION_SERVICIO_CACHE:
        return _OPCION_SERVICIO_CACHE[opcion_id]

    opcion = crud.crud_opcion_servicio.get(db, opcion_id)
    if not opcion:
        return None

    servicio_id = opcion.servicio_id
    _OPCION_SERVICIO_CACHE[opcion_id] = servicio_id
    return servicio_id


# ---------------------------
# Helpers varios
# ---------------------------


def _ceil_to_step(dt: datetime, step_minutes: int) -> datetime:
    """Redondea dt hacia arriba al siguiente múltiplo de 'step_minutes'."""
    minute = (dt.minute // step_minutes) * step_minutes
    base = dt.replace(minute=minute, second=0, microsecond=0)
    if base < dt:
        base += timedelta(minutes=step_minutes)
    return base


def pick_best_slot(slots: List[Slot], prefer: Optional[time]) -> Optional[Slot]:
    """Devuelve el primer slot >= prefer (si viene), o el primero de la lista."""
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
    opcion_servicio_id: Optional[UUID] = None


def _es_festivo(db: Session, empresa_id: UUID, zona_id: UUID, d: date) -> bool:
    """
    Devuelve True si 'd' es festivo para la empresa/zona, soportando:
    - fecha exacta (YYYY-MM-DD)
    - regla recurrente (dia/mes)
    El CRUD debe considerar también festivos "generales" (zona_id NULL).
    """
    try:
        reg = crud.crud_festivo_zona.get_for_date(db, empresa_id, zona_id, d)
        return bool(reg)
    except Exception:
        # Si el CRUD aún no implementa get_for_date, que no reviente
        return False


def _rango_dt(fecha_: date, h_ini: time, h_fin: time) -> Tuple[datetime, datetime]:
    """Convierte pares fecha/hora a datetimes para comparar solapes."""
    dt_ini = datetime.combine(fecha_, h_ini)
    dt_fin = datetime.combine(fecha_, h_fin)
    return dt_ini, dt_fin


def _rango_de_asignacion(a: Any) -> Tuple[datetime, datetime]:
    """
    Calcula dt_inicio/dt_fin de una asignación existente de forma tolerante
    (acepta modelos con hora_fin o con duracion_total).
    """
    fecha_a: date = getattr(a, "fecha")
    h_ini: time = getattr(a, "hora_inicio")
    h_fin: Optional[time] = getattr(a, "hora_fin", None)
    if h_fin is None:
        dur = int(getattr(a, "duracion_total", 0)) or 0
        dt_ini = datetime.combine(fecha_a, h_ini)
        dt_fin = dt_ini + timedelta(minutes=dur)
    else:
        dt_ini, dt_fin = _rango_dt(fecha_a, h_ini, h_fin)
    return dt_ini, dt_fin


def _solapan(a_ini: datetime, a_fin: datetime, b_ini: datetime, b_fin: datetime) -> bool:
    """Solape en rango [ini, fin) estilo '[)'."""
    return a_ini < b_fin and b_ini < a_fin


def _generar_slots_para_jornada(
    j_ini: time,
    j_fin: time,
    fecha: date,
    duracion_total_min: int,
    step_min: int,
    prefer_hora: Optional[time],
    validar_cb,
    limit: int = 0,  # 0 = sin límite
) -> List[Slot]:
    """Genera slots válidos dentro de la jornada [j_ini, j_fin)."""
    slots: List[Slot] = []
    bloque = timedelta(minutes=duracion_total_min)
    step = timedelta(minutes=step_min)

    if j_ini >= j_fin:
        return slots

    j_ini_dt = datetime.combine(fecha, j_ini)
    j_fin_dt = datetime.combine(fecha, j_fin)

    # Punto de arranque por defecto
    current_time = j_ini_dt

    # Evitar horas pasadas si es hoy
    hoy = date.today()
    if fecha == hoy:
        now = datetime.now()
        if now < j_fin_dt:
            current_time = max(current_time, _ceil_to_step(now, step_min))

    # Si viene prefer_hora, arrancamos desde ahí (alineado al step)
    if prefer_hora:
        prefer_dt = _ceil_to_step(datetime.combine(fecha, prefer_hora), step_min)
        if prefer_dt < j_fin_dt:
            current_time = max(current_time, prefer_dt)

    while current_time + bloque <= j_fin_dt:
        h_ini = current_time.time()
        h_fin = (current_time + bloque).time()

        estado = validar_cb(h_ini, h_fin)
        if estado in ("valido", "advertencia"):
            slots.append(
                Slot(
                    hora_inicio=h_ini,
                    hora_fin=h_fin,
                    capacidad_cumplida=True,
                    motivos=[] if estado == "valido" else [estado],
                )
            )
            # si hay límite y llegamos, cortamos
            if limit and len(slots) >= limit:
                break

        current_time += step

    # (Opcional) podrías reordenar priorizando prefer_hora, pero ya lo hace pick_best_slot
    return slots


def _buscar_mejor_alternativa(
    *,
    fecha_base: date,
    zona,
    zona_id: UUID,
    empresa_id: UUID,
    tipo_servicio_id_repr: Optional[UUID],
    bloque_duracion: int,
    step_min: int,
    prefer_hora: Optional[time],
    db: Session,
    orden_id: Optional[UUID],
    opcion_servicio_id: Optional[UUID],
    ignore_asignacion_id: Optional[UUID],
    limit: int,
) -> Optional[Tuple[date, Slot]]:
    """
    Busca un slot alternativo en días cercanos, usando precarga de asignaciones
    para minimizar llamadas a validar_asignacion.

    Devuelve (fecha_candidata, slot) o None.
    """
    if not tipo_servicio_id_repr:
        return None

    max_days = 7
    step_min = step_min or STEP_MINUTES

    for offset in range(1, max_days + 1):
        for cand_date in (fecha_base + timedelta(days=offset), fecha_base - timedelta(days=offset)):
            es_festivo_cand = _es_festivo(db, empresa_id, zona_id, cand_date)
            jornada_cand = horario_para_fecha(zona, cand_date, es_festivo=es_festivo_cand)

            if es_festivo_cand and not bool(getattr(zona, "festivo_habil", False)):
                jornada_cand = None

            if not jornada_cand:
                continue

            j_ini, j_fin = jornada_cand

            # Precarga de asignaciones del día candidato
            try:
                dt_ini = datetime.combine(cand_date, time(0, 0, 0))
                dt_fin = datetime.combine(cand_date, time(23, 59, 59))
                asignaciones_cand = crud.crud_servicio_asignado.listar_en_rango(
                    db=db,
                    empresa_id=empresa_id,
                    zona_id=zona_id,
                    dt_inicio=dt_ini,
                    dt_fin=dt_fin,
                )
            except Exception:
                asignaciones_cand = None

            def _validar_mem(h_ini: time, h_fin: time) -> str:
                if not tipo_servicio_id_repr:
                    return "valido"

                # Fast-path: comprobar solapes solo en memoria
                if asignaciones_cand is not None:
                    slot_ini_dt, slot_fin_dt = _rango_dt(cand_date, h_ini, h_fin)
                    for a in asignaciones_cand:
                        try:
                            a_ini_dt, a_fin_dt = _rango_de_asignacion(a)
                        except Exception:
                            continue
                        if _solapan(a_ini_dt, a_fin_dt, slot_ini_dt, slot_fin_dt):
                            return "ocupado"
                    return "valido"

                # Fallback: usar validar_asignacion completa
                asignacion_simulada = AsignacionParaValidar(
                    zona_id=zona_id,
                    tipo_servicio_id=tipo_servicio_id_repr,
                    fecha=cand_date,
                    hora_inicio=h_ini,
                    duracion_total=bloque_duracion,
                    estado_validacion="valido",
                    estado_confirmacion="pendiente",
                    orden_id=orden_id,
                    opcion_servicio_id=opcion_servicio_id,
                )
                return crud.crud_servicio_asignado.validar_asignacion(
                    db=db,
                    empresa_id=empresa_id,
                    asignacion=asignacion_simulada,
                    ignore_asignacion_id=ignore_asignacion_id,
                )

            slots_cand = _generar_slots_para_jornada(
                j_ini=j_ini,
                j_fin=j_fin,
                fecha=cand_date,
                duracion_total_min=bloque_duracion,
                step_min=step_min,
                prefer_hora=prefer_hora,
                validar_cb=_validar_mem,
                limit=limit,
            )

            mejor_cand = pick_best_slot(slots_cand, prefer_hora)
            if mejor_cand is None:
                continue

            # Si hemos usado solo memoria, validamos ahora en serio el slot elegido
            if asignaciones_cand is not None:
                asignacion_simulada = AsignacionParaValidar(
                    zona_id=zona_id,
                    tipo_servicio_id=tipo_servicio_id_repr,
                    fecha=cand_date,
                    hora_inicio=mejor_cand.hora_inicio,
                    duracion_total=bloque_duracion,
                    estado_validacion="valido",
                    estado_confirmacion="pendiente",
                    orden_id=orden_id,
                    opcion_servicio_id=opcion_servicio_id,
                )
                estado_real = crud.crud_servicio_asignado.validar_asignacion(
                    db=db,
                    empresa_id=empresa_id,
                    asignacion=asignacion_simulada,
                    ignore_asignacion_id=ignore_asignacion_id,
                )
                if estado_real not in ("valido", "advertencia"):
                    continue
                if estado_real == "advertencia" and "advertencia" not in mejor_cand.motivos:
                    mejor_cand.motivos.append("advertencia")

            return cand_date, mejor_cand

    return None


def _requerir_opcion_si_servicio_tiene_opciones(
    db: Session,
    tipo_servicio_id: Optional[UUID],
    opcion_servicio_id: Optional[UUID],
    orden_id: Optional[UUID],
) -> None:
    """
    Si el tipo de servicio tiene opciones definidas y la petición NO incluye
    opcion_servicio_id (y tampoco viene ligada a una orden_id), se obliga
    a elegir una.

    Objetivo: evitar el camino caro por 'servicio' cuando ya hay modelo
    de opciones más específico (y de paso aligerar tiempos de respuesta).
    """
    # Sin tipo de servicio, no podemos decidir nada
    if not tipo_servicio_id:
        return

    # Si ya viene opción, todo OK
    if opcion_servicio_id is not None:
        return

    # Si se consulta por orden_id, dejamos que la lógica de orden derive lo que toque
    if orden_id:
        return

    # Cacheamos si este servicio tiene al menos una opción
    cached_flag = _SERVICIO_TIENE_OPCIONES_CACHE.get(tipo_servicio_id)
    if cached_flag is not None:
        if cached_flag:
            # ya sabemos que tiene opciones -> forzamos a elegir
            raise HTTPException(
                status_code=422,
                detail="Debe seleccionar una opción de servicio para este tipo de servicio.",
            )
        # si no tiene opciones, nada que hacer
        return

    # ¿Este servicio tiene alguna opción? (solo se consulta la primera vez)
    hay_opcion = (
        db.query(OpcionServicio)
        .filter(OpcionServicio.servicio_id == tipo_servicio_id)
        .first()
    )
    flag = bool(hay_opcion)
    _SERVICIO_TIENE_OPCIONES_CACHE[tipo_servicio_id] = flag

    if flag:
        # 422 para distinguir de errores de validación básica
        raise HTTPException(
            status_code=422,
            detail="Debe seleccionar una opción de servicio para este tipo de servicio.",
        )


@router.get("/", response_model=DisponibilidadResponse)
def consultar_disponibilidad(
    q: SolicitudDisponibilidad = Depends(),
    db: Session = Depends(get_db),
    empresa=Depends(get_empresa_actual),
    # parámetros opcionales para acotar la respuesta sin romper compatibilidad
    limit: int = 10,  # 0 = sin límite; p.ej. &limit=60 para 60 slots máx
    buscar_alternativas: bool = False,
):
    """
    - Requiere: zona_id y fecha.
    - Y al menos uno de: tipo_servicio_id, duracion_minutos, orden_id.
    - Si viene orden_id, la duración es la del servicio más largo de la orden (duración + buffer).
    - Si buscar_alternativas=True, intenta encontrar un slot en días cercanos
      de forma optimizada (pocas llamadas a validar_asignacion).
    """
    # ⏱ inicio de medición
    t0 = time_module.perf_counter()

    # Precarga global de requisitos (una sola vez por proceso)
    _preload_requisitos_global(db)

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
    zona = _get_zona_cached(db, zona_id)
    if zona is None or zona.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="Zona no válida")

    # --- recoger opcion_servicio_id y obligar a elegir opción si procede ---
    opcion_id: Optional[UUID] = getattr(q, "opcion_servicio_id", None)
    _requerir_opcion_si_servicio_tiene_opciones(
        db=db,
        tipo_servicio_id=q.tipo_servicio_id,
        opcion_servicio_id=opcion_id,
        orden_id=q.orden_id,
    )

    # ⏱ tiempo tras validación de zona/opción
    t_zona = time_module.perf_counter()

    # --- Duración y tipo-servicio "representativo" ---
    tipo_servicio_id_repr: Optional[UUID] = q.tipo_servicio_id  # para validar reglas
    duracion_total: Optional[int] = None
    requerimientos_base: Optional[List[TipoServicioRecurso]] = None

    # 2) Si hay orden, derivar duración efectiva (servicio de mayor duración + buffer)
    if q.orden_id:
        orden = crud.crud_orden_servicio.get_by_id(db, q.orden_id, empresa.id)
        if not orden:
            raise HTTPException(status_code=404, detail="Orden no encontrada")

        # Si la orden ya tiene zona, usarla como preferente
        if getattr(orden, "zona_id", None):
            zona_id = orden.zona_id
            zona = _get_zona_cached(db, zona_id)
            if zona is None or zona.empresa_id != empresa.id:
                raise HTTPException(status_code=404, detail="Zona de la orden no válida")

        detalles = getattr(orden, "detalles", None)
        if detalles:
            # Guardamos también los requisitos para el servicio que resulte "representativo"
            duraciones: List[Tuple[UUID, int, List[TipoServicioRecurso]]] = []
            for det in detalles:
                servicio_id = getattr(det, "servicio_id", None)
                if not servicio_id:
                    continue
                # Obtener requisitos de este servicio una sola vez (con caché global)
                reqs_det = _get_reqs_por_servicio(db, servicio_id)
                if not reqs_det:
                    continue
                dur = max(req.duracion + req.buffer for req in reqs_det)
                duraciones.append((servicio_id, dur, reqs_det))
            if duraciones:
                tipo_servicio_id_repr, duracion_total, reqs_repr = max(
                    duraciones, key=lambda t: t[1]
                )
                requerimientos_base = reqs_repr

    # --- soporte de opcion_servicio_id como representativo ---
    if opcion_id:
        servicio_id_opcion = _get_opcion_servicio_id_cached(db, opcion_id)
        if not servicio_id_opcion:
            raise HTTPException(status_code=404, detail="Opción de servicio no válida")

        empresa_id_servicio = _get_servicio_empresa_cached(db, servicio_id_opcion)
        if not empresa_id_servicio or empresa_id_servicio != empresa.id:
            raise HTTPException(status_code=404, detail="Opción de servicio no válida para esta empresa")

        # Si también vino tipo_servicio_id, debe coincidir con el servicio de la opción
        if q.tipo_servicio_id and servicio_id_opcion != q.tipo_servicio_id:
            raise HTTPException(status_code=400, detail="La opción no pertenece al tipo de servicio indicado")

        # Forzamos el "representativo" al servicio dueño de la opción
        tipo_servicio_id_repr = servicio_id_opcion

    # 4) Si no se pudo derivar de la orden:
    if duracion_total is None:
        # Prioriza duración por opción si viene opcion_servicio_id
        if opcion_id:
            reqs = _get_reqs_por_opcion(db, opcion_id)
            if not reqs and q.duracion_minutos is None:
                raise HTTPException(
                    status_code=400,
                    detail="La opción no tiene requerimientos definidos",
                )
            if reqs:
                duracion_total = max(r.duracion + r.buffer for r in reqs)
                requerimientos_base = reqs
            else:
                duracion_total = q.duracion_minutos
            # tipo_servicio_id_repr ya fue fijado arriba con el servicio de la opción

        elif q.tipo_servicio_id:
            empresa_id_servicio = _get_servicio_empresa_cached(db, q.tipo_servicio_id)
            if empresa_id_servicio is None or empresa_id_servicio != empresa.id:
                raise HTTPException(status_code=404, detail="Tipo de servicio no válido")

            reqs = _get_reqs_por_servicio(db, q.tipo_servicio_id)
            if not reqs and q.duracion_minutos is None:
                raise HTTPException(
                    status_code=400,
                    detail="Tipo de servicio sin requerimientos definidos",
                )

            if reqs:
                duracion_total = max(req.duracion + req.buffer for req in reqs)
                requerimientos_base = reqs
            else:
                duracion_total = q.duracion_minutos

            tipo_servicio_id_repr = q.tipo_servicio_id

        elif q.duracion_minutos is not None:
            duracion_total = q.duracion_minutos
            if duracion_total < 1:
                raise HTTPException(status_code=400, detail="duracion_minutos debe ser >= 1")
        else:
            raise HTTPException(
                status_code=400,
                detail="No se pudo determinar la duración para la disponibilidad",
            )

    # Si sigue sin haber requerimientos_base, los intentamos cargar ahora (caso orden sin detalles válidos)
    if requerimientos_base is None and tipo_servicio_id_repr:
        if opcion_id:
            requerimientos_base = _get_reqs_por_opcion(db, opcion_id)
        else:
            requerimientos_base = _get_reqs_por_servicio(db, tipo_servicio_id_repr)

    # ⏱ tiempo hasta cálculo de duración / parámetros (incluye zona + orden + requisitos)
    t_duracion = time_module.perf_counter()

    # 5) Generar bloques posibles dentro de la jornada (respetando festivos)
    step_min = STEP_MINUTES
    bloque_duracion = int(duracion_total)

    # ¿Es festivo ese día?
    es_festivo = _es_festivo(db, empresa.id, zona_id, q.fecha)

    # --- preparar avisos para el front ---
    avisos_dia: list[str] = []
    dow = q.fecha.weekday()  # 0=Lunes ... 5=Sábado, 6=Domingo
    sabado = dow == 5
    domingo = dow == 6

    if es_festivo and not bool(getattr(zona, "festivo_habil", False)):
        avisos_dia.append("festivo_no_habil")
    if sabado and not bool(getattr(zona, "sabado_habil", False)):
        avisos_dia.append("sabado_no_habil")
    if domingo and not bool(getattr(zona, "domingo_habil", False)):
        avisos_dia.append("domingo_no_habil")

    # Pide la jornada para esa fecha respetando sábado/domingo y festivo
    jornada: Optional[Tuple[time, time]] = horario_para_fecha(zona, q.fecha, es_festivo=es_festivo)

    # Si es festivo y la zona NO es hábil en festivo, cerrar explícitamente
    if es_festivo and not bool(getattr(zona, "festivo_habil", False)):
        jornada = None

    # === Precarga de asignaciones del día (optimización N+1) ===
    asignaciones_del_dia: Optional[List[Any]] = None
    asignaciones_rangos: Optional[List[Tuple[datetime, datetime]]] = None

    if jornada:
        j_ini_jornada, j_fin_jornada = jornada
        try:
            dt_ini = datetime.combine(q.fecha, j_ini_jornada)
            dt_fin = datetime.combine(q.fecha, j_fin_jornada)
            asignaciones_del_dia = crud.crud_servicio_asignado.listar_en_rango(
                db=db,
                empresa_id=empresa.id,
                zona_id=zona_id,
                dt_inicio=dt_ini,
                dt_fin=dt_fin,
            )
        except Exception:
            asignaciones_del_dia = None
    else:
        # Si no hay jornada no habrá slots, y tampoco necesitamos cargar asignaciones
        asignaciones_del_dia = None

    cache_requisitos_otras: Dict[UUID, List[TipoServicioRecurso]] = {}

    # _validar: ordenar una vez por hora_inicio para poder cortar antes
    if asignaciones_del_dia:
        try:
            asignaciones_del_dia.sort(
                key=lambda a: getattr(a, "hora_inicio", time(0, 0))
            )
            # Precalcular rangos datetime una sola vez
            rangos: List[Tuple[datetime, datetime]] = []
            for a in asignaciones_del_dia:
                try:
                    a_ini_dt, a_fin_dt = _rango_de_asignacion(a)
                    rangos.append((a_ini_dt, a_fin_dt))
                except Exception:
                    continue
            asignaciones_rangos = rangos

            # Prefetch de requisitos de las otras asignaciones (para evitar muchas queries dentro de validar_asignacion)
            opcion_ids = {
                getattr(a, "opcion_servicio_id")
                for a in asignaciones_del_dia
                if getattr(a, "opcion_servicio_id", None) is not None
            }
            servicio_ids = {
                getattr(a, "tipo_servicio_id")
                for a in asignaciones_del_dia
                if getattr(a, "opcion_servicio_id", None) is None
            }

            requisitos_por_opcion: Dict[UUID, List[TipoServicioRecurso]] = {}
            requisitos_por_servicio: Dict[UUID, List[TipoServicioRecurso]] = {}

            if opcion_ids:
                # reutilizamos helpers de caché global
                for op_id in opcion_ids:
                    requisitos_por_opcion[op_id] = _get_reqs_por_opcion(db, op_id)

            if servicio_ids:
                for srv_id in servicio_ids:
                    requisitos_por_servicio[srv_id] = _get_reqs_por_servicio(db, srv_id)

            # Construimos cache_requisitos_otras por id de asignación
            for a in asignaciones_del_dia:
                asig_id = getattr(a, "id", None)
                if asig_id is None:
                    continue
                op_id = getattr(a, "opcion_servicio_id", None)
                if op_id is not None:
                    cache_requisitos_otras[asig_id] = requisitos_por_opcion.get(op_id, [])
                else:
                    srv_id = getattr(a, "tipo_servicio_id", None)
                    if srv_id is not None:
                        cache_requisitos_otras[asig_id] = requisitos_por_servicio.get(srv_id, [])
        except Exception:
            # si algo falla al ordenar o precalcular, seguimos sin romper el cálculo
            asignaciones_rangos = None
            cache_requisitos_otras = {}

    # ⏱ tiempo hasta precarga de asignaciones / jornada
    t_precarga = time_module.perf_counter()

    # Métricas de las llamadas "caras" a validar_asignacion
    total_validacion_db_ms = 0.0
    total_validacion_calls = 0

    # Caché de recursos por tipo para toda la petición
    cache_recursos: Dict[str, Any] = {}

    # Callback de validación de solapes/capacidad (con fast-path sin DB)
    def _validar(h_ini: time, h_fin: time) -> str:
        nonlocal total_validacion_db_ms, total_validacion_calls

        if not tipo_servicio_id_repr:
            return "valido"

        # Fast-path en memoria si tenemos precarga de rangos
        if asignaciones_rangos is not None:
            slot_ini_dt, slot_fin_dt = _rango_dt(q.fecha, h_ini, h_fin)
            hay_posible_solape = False

            for a_ini_dt, a_fin_dt in asignaciones_rangos:
                # La lista está ordenada por hora_inicio: si esta asignación ya
                # empieza después del fin del slot, las siguientes también,
                # así que podemos cortar aquí.
                if a_ini_dt >= slot_fin_dt:
                    break

                if _solapan(a_ini_dt, a_fin_dt, slot_ini_dt, slot_fin_dt):
                    hay_posible_solape = True
                    break

            # Si no hemos detectado ningún posible solape, damos el slot por válido
            if not hay_posible_solape:
                return "valido"

        # Fallback a la validación "real" (incluye reglas de capacidad, recursos, etc.)
        asignacion_simulada = AsignacionParaValidar(
            zona_id=zona_id,
            tipo_servicio_id=tipo_servicio_id_repr,
            fecha=q.fecha,
            hora_inicio=h_ini,
            duracion_total=bloque_duracion,
            estado_validacion="valido",
            estado_confirmacion="pendiente",
            orden_id=q.orden_id,
            opcion_servicio_id=opcion_id,
        )
        t_ini_valid = time_module.perf_counter()
        estado = crud.crud_servicio_asignado.validar_asignacion(
            db=db,
            empresa_id=empresa.id,
            asignacion=asignacion_simulada,
            ignore_asignacion_id=q.ignore_asignacion_id,
            skip_horario=True,
            requerimientos_precargados=requerimientos_base,
            otras_asignaciones_precargadas=asignaciones_del_dia,
            cache_recursos=cache_recursos,
            cache_requisitos_otras=cache_requisitos_otras,
        )
        t_fin_valid = time_module.perf_counter()
        total_validacion_db_ms += (t_fin_valid - t_ini_valid) * 1000.0
        total_validacion_calls += 1
        return estado

    slots: List[Slot] = []
    if jornada:
        j_ini, j_fin = jornada
        slots = _generar_slots_para_jornada(
            j_ini=j_ini,
            j_fin=j_fin,
            fecha=q.fecha,
            duracion_total_min=bloque_duracion,
            step_min=step_min,
            prefer_hora=q.prefer_hora,  # acota el arranque del bucle
            validar_cb=_validar,
            limit=limit,  # tope opcional de slots
        )

    # 6) Elegir “mejor alternativa” en el mismo día
    mejor = pick_best_slot(slots, q.prefer_hora)

    # ⏱ tiempo tras generación de slots (mismo día)
    t_slots = time_module.perf_counter()

    # 7) Buscar alternativa en días cercanos SOLO si se pide explícitamente
    mejor_alternativa: Optional[Slot] = mejor
    if mejor is None and buscar_alternativas:
        alt = _buscar_mejor_alternativa(
            fecha_base=q.fecha,
            zona=zona,
            zona_id=zona_id,
            empresa_id=empresa.id,
            tipo_servicio_id_repr=tipo_servicio_id_repr,
            bloque_duracion=bloque_duracion,
            step_min=step_min,
            prefer_hora=q.prefer_hora,
            db=db,
            orden_id=q.orden_id,
            opcion_servicio_id=opcion_id,
            ignore_asignacion_id=q.ignore_asignacion_id,
            limit=limit,
        )
        if alt is not None:
            _fecha_alt, mejor_slot_alt = alt
            mejor_alternativa = mejor_slot_alt

    # ⏱ tiempo final tras alternativas
    t_alt = time_module.perf_counter()

    # Log de tiempos (en ms) y contexto útil, con breakdown interno de t_duracion
    try:
        logger.info(
            (
                "disponibilidad zona=%s fecha=%s "
                "t_duracion=%.1fms t_zona=%.1fms t_duracion_calc=%.1fms "
                "t_precarga=%.1fms t_slots=%.1fms t_alt=%.1fms "
                "t_validar_db=%.1fms validar_llamadas=%d "
                "slots=%d limit=%d buscar_alternativas=%s"
            ),
            str(zona_id),
            str(q.fecha),
            (t_duracion - t0) * 1000,
            (t_zona - t0) * 1000,
            (t_duracion - t_zona) * 1000,
            (t_precarga - t_duracion) * 1000,
            (t_slots - t_precarga) * 1000,
            (t_alt - t_slots) * 1000,
            total_validacion_db_ms,
            total_validacion_calls,
            len(slots),
            limit,
            buscar_alternativas,
        )
    except Exception:
        # nunca romper la respuesta por culpa del logging
        pass

    # 8) Respuesta normal (con o sin mejor_alternativa)
    return DisponibilidadResponse(
        fecha=q.fecha,
        zona_id=zona_id,
        slots=slots,
        mejor_alternativa=mejor_alternativa,
        avisos_dia=avisos_dia,
    )
