from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from uuid import UUID
from datetime import datetime, timedelta, date, time
from typing import List

from app.api.deps import get_db, get_empresa_actual
from app import crud
from app.schemas.servicio_asignado import ServicioAsignadoCreate

router = APIRouter(prefix="/disponibilidad", tags=["disponibilidad"])

@router.get("/")
def consultar_disponibilidad(
    zona_id: UUID = Query(...),
    tipo_servicio_id: UUID = Query(...),
    fecha: date = Query(...),
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual)
):
    # 1. Validar zona
    zona = crud.crud_zona_geografica.get(db, zona_id)
    if zona is None or zona.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="Zona no válida")

    # 2. Validar tipo de servicio
    tipo_servicio = crud.crud_servicio.get(db, tipo_servicio_id)
    if tipo_servicio is None or tipo_servicio.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="Tipo de servicio no válido")

    # 3. Obtener requerimientos
    requerimientos = crud.crud_tipo_servicio_recurso.get_by_servicio(db, tipo_servicio_id)
    if not requerimientos:
        raise HTTPException(status_code=400, detail="Tipo de servicio sin requerimientos definidos")

    # 4. Calcular duración total (máxima entre todos los requerimientos)
    duracion_total = max(req.duracion + req.buffer for req in requerimientos)

    # 5. Generar bloques posibles dentro de la jornada laboral
    bloques = []
    jornada_inicio_dt = datetime.combine(fecha, zona.jornada_inicio)
    jornada_fin_dt = datetime.combine(fecha, zona.jornada_fin)
    step = timedelta(minutes=15)
    bloque_duracion = timedelta(minutes=duracion_total)

    current_time = jornada_inicio_dt

    while current_time + bloque_duracion <= jornada_fin_dt:
        hora_inicio = current_time.time()

        # Crear asignación simulada
        asignacion_simulada = ServicioAsignadoCreate(
            zona_id=zona_id,
            tipo_servicio_id=tipo_servicio_id,
            fecha=fecha,
            hora_inicio=hora_inicio,
            duracion_total=duracion_total,
            estado_validacion="valido",  # temporal, se sobrescribe
            estado_confirmacion="pendiente"
        )

        estado = crud.crud_servicio_asignado.validar_asignacion(
            db=db,
            empresa_id=empresa.id,
            asignacion=asignacion_simulada
        )

        if estado in ("valido", "advertencia"):
            bloques.append({
                "hora_inicio": hora_inicio.strftime("%H:%M"),
                "hora_fin": (current_time + bloque_duracion).time().strftime("%H:%M"),
                "estado": estado
            })

        current_time += step

    return {
        "fecha": str(fecha),
        "zona_id": str(zona_id),
        "tipo_servicio_id": str(tipo_servicio_id),
        "duracion_minutos": duracion_total,
        "disponibilidad": bloques
    }
