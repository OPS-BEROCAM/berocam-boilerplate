# app/services/recurrencia.py
from datetime import date, timedelta
from dateutil.relativedelta import relativedelta
from uuid import UUID
from app.schemas.servicio_asignado import ServicioAsignadoCreate, EstadoValidacion, EstadoConfirmacion
from app.crud.servicio_asignado import crud_servicio_asignado
from sqlalchemy.orm import Session

def expandir_recurrencia_asignacion(
    *,
    db: Session,
    empresa_id: UUID,
    base: ServicioAsignadoCreate,
    repetir_cada: int,
    fecha_fin_servicio: date | None,
    forzar: bool
) -> dict:
    """
    Crea repeticiones cada `repetir_cada` días desde base.fecha + repetir_cada
    hasta < base.fecha + 1 año (exclusivo). Si existe fecha_fin_servicio, recorta.
    Las repeticiones NO tienen orden_id (orden_id = None).
    Si validar_asignacion => 'conflicto' y forzar=False => se omite esa ocurrencia.
    Evita duplicar si ya hay asignación con misma (empresa,zona,serv,timestamp).
    """
    assert repetir_cada and repetir_cada > 0

    start = base.fecha
    exclusive_end = start + relativedelta(years=1)                  # < 12/09/2026 para 12/09/2025
    if fecha_fin_servicio:
        # incluir fecha_fin ⇒ cortar en (fecha_fin + 1 día) como límite exclusivo
        exclusive_end = min(exclusive_end, fecha_fin_servicio + timedelta(days=1))

    created = 0
    skipped_conflict = 0
    skipped_duplicate = 0
    d = start + timedelta(days=repetir_cada)

    while d < exclusive_end:
        # check duplicado “mismo hueco”
        if crud_servicio_asignado.exists_equivalente(
            db=db,
            empresa_id=empresa_id,
            zona_id=base.zona_id,
            tipo_servicio_id=base.tipo_servicio_id,
            fecha=d,
            hora_inicio=base.hora_inicio,
        ):
            skipped_duplicate += 1
        else:
            # validar
            sim = ServicioAsignadoCreate(
                zona_id=base.zona_id,
                tipo_servicio_id=base.tipo_servicio_id,
                fecha=d,
                hora_inicio=base.hora_inicio,
                duracion_total=base.duracion_total,
                estado_validacion=base.estado_validacion,
                estado_confirmacion=EstadoConfirmacion.pendiente,  # por defecto
                orden_id=getattr(base, "orden_id", None),  # enlaza a la misma orden
            )
            estado = crud_servicio_asignado.validar_asignacion(
                db=db,
                empresa_id=empresa_id,
                asignacion=sim,
                ignore_asignacion_id=None,
            )
            if estado == EstadoValidacion.conflicto and not forzar:
                skipped_conflict += 1
            else:
                sim_final = sim.model_copy(update={"estado_validacion": estado})
                crud_servicio_asignado.create(db, obj_in=sim_final, empresa_id=empresa_id)
                created += 1

        d += timedelta(days=repetir_cada)

    return {
        "created": created,
        "skipped_conflict": skipped_conflict,
        "skipped_duplicate": skipped_duplicate,
    }
