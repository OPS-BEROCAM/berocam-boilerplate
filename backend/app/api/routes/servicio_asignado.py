from fastapi import APIRouter, Depends, HTTPException, Query, Path
from sqlalchemy.orm import Session
from uuid import UUID
from typing import List

from app.schemas.servicio_asignado import (
    ServicioAsignadoCreate,
    ServicioAsignadoUpdate,
    ServicioAsignadoEstadoConfirmacionUpdate,
    ServicioAsignadoRead,
    EstadoValidacion,
)

from app.services.recurrencia import expandir_recurrencia_asignacion

from app.api.deps import get_db, get_empresa_actual
from app.crud.servicio import crud_servicio
from app import crud

# Incluye {dominio} como parte de la ruta base
router = APIRouter(prefix="/asignaciones", tags=["asignaciones"])

# GET /{dominio}/asignaciones
@router.get("/", response_model=List[ServicioAsignadoRead])
def listar_asignaciones(
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual)
):
    return crud.crud_servicio_asignado.get_multi_by_empresa(db, empresa.id)

# POST /{dominio}/asignaciones
@router.post("/", response_model=ServicioAsignadoRead)
def crear_asignacion(
    asignacion_in: ServicioAsignadoCreate,
    forzar: bool = Query(default=False),
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual)
):
    zona = crud.crud_zona_geografica.get(db, asignacion_in.zona_id)
    if zona is None or zona.empresa_id != empresa.id:
        raise HTTPException(status_code=400, detail="Zona inválida")

    tipo_servicio = crud.crud_servicio.get(db, asignacion_in.tipo_servicio_id)
    if tipo_servicio is None or tipo_servicio.empresa_id != empresa.id:
        raise HTTPException(status_code=400, detail="Tipo de servicio inválido")

    estado_validacion = crud.crud_servicio_asignado.validar_asignacion(
        db=db,
        empresa_id=empresa.id,
        asignacion=asignacion_in
    )

    if estado_validacion == EstadoValidacion.conflicto and not forzar:
        raise HTTPException(
            status_code=409,
            detail="Asignación en conflicto. No se puede registrar sin forzar."
        )

    asignacion_final = asignacion_in.model_copy(update={"estado_validacion": estado_validacion})
    creada = crud.crud_servicio_asignado.create(db, obj_in=asignacion_final, empresa_id=empresa.id)
    
    # EXPANSIÓN por días si el servicio lo pide
    servicio = crud_servicio.get(db, asignacion_in.tipo_servicio_id)
    repetir_cada = int(getattr(servicio, "repetir_cada", 0) or 0)
    fecha_fin_servicio = getattr(servicio, "fecha_fin", None)

    if repetir_cada > 0:
        expandir_recurrencia_asignacion(
            db=db,
            empresa_id=empresa.id,
            base=asignacion_final,
            repetir_cada=repetir_cada,
            fecha_fin_servicio=fecha_fin_servicio,
            forzar=forzar,
        )

    return creada

# GET /{dominio}/asignaciones/{asignacion_id}
@router.get("/{asignacion_id}", response_model=ServicioAsignadoRead)
def obtener_asignacion(
    asignacion_id: UUID,
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual)
):
    asignacion = crud.crud_servicio_asignado.get(db, asignacion_id)
    if asignacion is None or asignacion.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="Asignación no encontrada")
    return asignacion

# PUT /{dominio}/asignaciones/{asignacion_id}
@router.put("/{asignacion_id}", response_model=ServicioAsignadoRead)
def actualizar_asignacion(
    asignacion_id: UUID,
    asignacion_in: ServicioAsignadoUpdate,
    forzar: bool = Query(default=False),
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual)
):
    asignacion = crud.crud_servicio_asignado.get_by_empresa(db, asignacion_id, empresa.id)
    if not asignacion:
      raise HTTPException(status_code=404, detail="Asignación no encontrada")


    asignacion_simulada = asignacion_in
    
    estado_validacion = crud.crud_servicio_asignado.validar_asignacion(
        db=db,
        empresa_id=empresa.id,
        asignacion=asignacion_simulada,
        ignore_asignacion_id=asignacion.id
    )

    if estado_validacion == EstadoValidacion.conflicto and not forzar:
        raise HTTPException(
            status_code=409,
            detail="Asignación en conflicto. No se puede actualizar sin forzar."
        )

    asignacion_actualizada = asignacion_in.model_copy(
    update={"estado_validacion": estado_validacion}
)
    return crud.crud_servicio_asignado.update(
        db, db_obj=asignacion, obj_in=asignacion_actualizada
    )

@router.patch("/{asignacion_id}/confirmacion", response_model=ServicioAsignadoRead)
def actualizar_estado_confirmacion_asignacion(
    asignacion_id: UUID,
    payload: ServicioAsignadoEstadoConfirmacionUpdate,
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual)
):
    asignacion = crud.crud_servicio_asignado.get_by_empresa(db, asignacion_id, empresa.id)
    if not asignacion:
        raise HTTPException(status_code=404, detail="Asignación no encontrada")

    # Solo cambiamos el estado de confirmación, sin revalidar agenda
    return crud.crud_servicio_asignado.update(
        db, db_obj=asignacion, obj_in={"estado_confirmacion": payload.estado_confirmacion}
    )
    
# DELETE /{dominio}/asignaciones/{asignacion_id}
@router.delete("/{asignacion_id}")
def eliminar_asignacion(
    asignacion_id: UUID,
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual)
):
    asignacion = crud.crud_servicio_asignado.get(db, asignacion_id)
    if asignacion is None or asignacion.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="Asignación no encontrada")

    crud.crud_servicio_asignado.remove(db, id=asignacion_id)
    return {"detail": "Asignación eliminada"}
