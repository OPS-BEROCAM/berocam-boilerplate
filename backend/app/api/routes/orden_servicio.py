from fastapi import APIRouter, Depends, HTTPException, Path, Query
from sqlalchemy.orm import Session
from typing import List, Optional, Tuple, Sequence
from uuid import UUID
from datetime import date

from app.schemas.orden_servicio import (
    OrdenServicioCreate,
    OrdenServicioRead,
    OrdenServicioUpdate,
    OrdenCambioEstado,
    EstadoOrden,
    EnviarQROperadorRequest,
    EnviarQROperadorResponse,
    OrdenAsignarResponsableRequest,
    OrdenAsignarResponsableResponse
)
from app.schemas.servicio_asignado import (
    ServicioAsignadoCreate,
    EstadoValidacion,
    EstadoConfirmacion,
)
from app.api.deps import get_db, get_current_user, get_empresa_actual
from app.models.user import User
from app.models.empresa import Empresa
from app.crud.orden_servicio import crud_orden_servicio
from app.crud.recurso import crud_recurso
from app.crud.servicio_asignado import crud_servicio_asignado
from app.crud.cuenta import crud_cuenta
from app.crud.direccion import crud_direccion
from app.crud.servicio import crud_servicio
from app.crud.opcion_servicio import crud_opcion_servicio
from app.crud.tipo_servicio_recurso import crud_tipo_servicio_recurso

from app.core.config import settings
from app.services.recurrencia import expandir_recurrencia_asignacion
from app.services.meta_service import send_meta_message
from app.services.qr_utils import build_access_qr_value, build_operator_qr_url

from app.utils.logger import logger
from app.core.settings_from_db import SettingsFromDB
from app.utils.datetime_tz import convert_datetimes

router = APIRouter(
    prefix="/ordenes-servicio",
    tags=["orden_servicio"],
)

# ---------------------------
# Helpers internos
# ---------------------------
def _validar_contexto_orden(
    db: Session,
    empresa_id: UUID,
    cuenta_id: UUID,
    direccion_id: UUID,
    servicio_ids: List[UUID],
) -> None:
    cuenta = crud_cuenta.get(db, cuenta_id, empresa_id)
    if not cuenta:
        raise HTTPException(status_code=400, detail="Cuenta inválida para esta empresa")

    direccion = crud_direccion.get(db, direccion_id)
    if not direccion or direccion.empresa_id != empresa_id:
        raise HTTPException(status_code=400, detail="Dirección inválida para esta empresa")

    for sid in servicio_ids:
        s = crud_servicio.get(db, sid)
        if not s or s.empresa_id != empresa_id:
            raise HTTPException(status_code=400, detail=f"Servicio {sid} inválido para esta empresa")


def _calcular_duracion_orden_por_opcion_o_servicio(
    db: Session,
    detalles: Sequence[object],
) -> Tuple[int, Optional[UUID], Optional[UUID]]:
    """
    Calcula la duración total (duración + buffer) tomando, para cada línea,
    los requisitos de la **opción** elegida (si existe), y si no, los del **tipo de servicio**.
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
            # Preferir requisitos por opción, si el CRUD lo soporta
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


def _obtener_recurrencia_desde_opcion(
    db: Session,
    servicio_id: UUID,
    opcion_id: UUID | None,
) -> tuple[int, date | None]:
    """
    Devuelve (repetir_cada_en_dias, fecha_fin_del_servicio).
    - Si viene opcion_id, usa esa opción (si está activa y pertenece al servicio).
    - Si no, toma alguna opción activa del servicio (la de mayor repetir_cada).
    """
    servicio = crud_servicio.get(db, servicio_id)
    fecha_fin_servicio = getattr(servicio, "fecha_fin", None)

    repetir_cada = 0
    if opcion_id:
        op = crud_opcion_servicio.get(db, opcion_id)
        if op and op.servicio_id == servicio_id and getattr(op, "activo", True):
            repetir_cada = int(getattr(op, "repetir_cada", 0) or 0)
    else:
        op = crud_opcion_servicio.get_best_for_recurrencia(db, servicio_id)
        if op:
            repetir_cada = int(getattr(op, "repetir_cada", 0) or 0)

    return repetir_cada, fecha_fin_servicio

def _normalize_phone(raw: str | None) -> str | None:
    if not raw:
        return None
    digits = "".join(ch for ch in str(raw) if ch.isdigit())
    return digits or None

# ---------------------------
# Endpoints
# ---------------------------

@router.post("/", response_model=OrdenServicioRead)
def crear_orden_servicio(
    *,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    empresa: Empresa = Depends(get_empresa_actual),
    orden_in: OrdenServicioCreate,
    forzar: bool = Query(default=False),
):
    tz = SettingsFromDB.get_empresa_timezone(db, empresa.id)
    servicio_ids = [d.servicio_id for d in getattr(orden_in, "detalles", [])]
    _validar_contexto_orden(
        db=db,
        empresa_id=empresa.id,
        cuenta_id=orden_in.cuenta_id,
        direccion_id=orden_in.direccion_id,
        servicio_ids=servicio_ids,
    )

    orden = crud_orden_servicio.create(
        db, obj_in=orden_in, user_id=user.id, empresa_id=empresa.id
    )

    if not servicio_ids:
        return convert_datetimes(
            crud_orden_servicio.get_by_id(db, orden_id=orden.id, empresa_id=empresa.id),
            tz,
        )

    # >>> NUEVO: calcular duración por opción/servicio y usar el "base" coherente
    duracion_total, base_servicio_id, base_opcion_id = _calcular_duracion_orden_por_opcion_o_servicio(
        db, getattr(orden_in, "detalles", [])
    )

    if getattr(orden_in, "zona_id", None) and getattr(orden_in, "fecha", None) and getattr(orden_in, "hora_inicio", None):
        asignacion_simulada = ServicioAsignadoCreate(
            zona_id=orden_in.zona_id,
            # usar el servicio que determinó la duración; si no, cae al primero
            tipo_servicio_id=base_servicio_id or (servicio_ids[0] if servicio_ids else None),
            # >>> NUEVO: pasar también la opción para validar con los requisitos correctos
            opcion_servicio_id=base_opcion_id,
            fecha=orden_in.fecha,
            hora_inicio=orden_in.hora_inicio,
            duracion_total=duracion_total,
            estado_validacion=EstadoValidacion.valido,
            estado_confirmacion=EstadoConfirmacion.pendiente,
            orden_id=orden.id,
        )

        estado = crud_servicio_asignado.validar_asignacion(
            db=db,
            empresa_id=empresa.id,
            asignacion=asignacion_simulada,
        )

        if estado == EstadoValidacion.conflicto and not forzar:
            crud_orden_servicio.remove(db, orden_id=orden.id)
            raise HTTPException(
                status_code=409,
                detail="Asignación en conflicto. No se puede registrar la orden sin forzar.",
            )

        asignacion_final = asignacion_simulada.model_copy(update={"estado_validacion": estado})
        
        # 1) Crear la asignación base vinculada a la orden
        crud_servicio_asignado.create(
            db, obj_in=asignacion_final, empresa_id=empresa.id
        )

        # 2) EXPANSIÓN POR RECURRENCIA: cada N días hasta +1 año (o hasta fecha_fin del servicio)
        detalle0 = next(iter(getattr(orden_in, "detalles", [])), None)
        opcion_id = getattr(detalle0, "opcion_servicio_id", None) if detalle0 else None

        repetir_cada, fecha_fin_servicio = _obtener_recurrencia_desde_opcion(
            db=db,
            servicio_id=(base_servicio_id or servicio_ids[0]),
            opcion_id=opcion_id,
        )

        if repetir_cada > 0:
            expandir_recurrencia_asignacion(
                db=db,
                empresa_id=empresa.id,
                base=asignacion_final,         # mismo horario/duración que la base
                repetir_cada=repetir_cada,     # N días
                fecha_fin_servicio=fecha_fin_servicio,
                forzar=forzar,                 # respeta “forzar” igual que la base
            )
            
    return convert_datetimes(
        crud_orden_servicio.get_by_id(db, orden_id=orden.id, empresa_id=empresa.id),
        tz,
    )


@router.get("/cuenta/{cuenta_id}", response_model=List[OrdenServicioRead])
def listar_ordenes_por_cuenta(
    cuenta_id: UUID = Path(...),
    db: Session = Depends(get_db),
    empresa: Empresa = Depends(get_empresa_actual),
):
    tz = SettingsFromDB.get_empresa_timezone(db, empresa.id)
    return convert_datetimes(
        crud_orden_servicio.get_all_by_cuenta(db, cuenta_id=cuenta_id, empresa_id=empresa.id),
        tz,
    )


@router.get("/", response_model=List[OrdenServicioRead])
def listar_ordenes_servicio(
    db: Session = Depends(get_db),
    empresa: Empresa = Depends(get_empresa_actual),
):
    tz = SettingsFromDB.get_empresa_timezone(db, empresa.id)
    return convert_datetimes(
        crud_orden_servicio.get_all_by_empresa(db, empresa_id=empresa.id),
        tz,
    )


@router.get("/{orden_id}", response_model=OrdenServicioRead)
def obtener_orden_servicio(
    orden_id: UUID = Path(...),
    db: Session = Depends(get_db),
    empresa: Empresa = Depends(get_empresa_actual),
):
    tz = SettingsFromDB.get_empresa_timezone(db, empresa.id)
    orden = crud_orden_servicio.get_by_id(db, orden_id=orden_id, empresa_id=empresa.id)
    if not orden:
        raise HTTPException(status_code=404, detail="Orden no encontrada")
    return convert_datetimes(orden, tz)


@router.patch("/{orden_id}", response_model=OrdenServicioRead)
def actualizar_orden_servicio(
    orden_in: OrdenServicioUpdate,
    orden_id: UUID = Path(...),
    db: Session = Depends(get_db),
    empresa: Empresa = Depends(get_empresa_actual),
):
    orden_existente = crud_orden_servicio.get_by_id(db, orden_id=orden_id, empresa_id=empresa.id)
    if not orden_existente:
        raise HTTPException(status_code=404, detail="Orden no encontrada")

    if orden_in.cuenta_id or orden_in.direccion_id:
        _validar_contexto_orden(
            db=db,
            empresa_id=empresa.id,
            cuenta_id=orden_in.cuenta_id or orden_existente.cuenta_id,
            direccion_id=orden_in.direccion_id or orden_existente.direccion_id,
            servicio_ids=[d.servicio_id for d in orden_existente.detalles],
        )

    tz = SettingsFromDB.get_empresa_timezone(db, empresa.id)
    return convert_datetimes(
        crud_orden_servicio.update(db, obj_in=orden_in, orden_id=orden_id, empresa_id=empresa.id),
        tz,
    )


@router.post("/{orden_id}/enviar-qr-operador", response_model=EnviarQROperadorResponse,
)
def enviar_qr_operador(
    orden_id: UUID = Path(...),
    payload: EnviarQROperadorRequest = ...,
    db: Session = Depends(get_db),
    empresa: Empresa = Depends(get_empresa_actual),
):
    """
    Envía al OPERADOR DE CAMPO un enlace con el QR de acceso para esta orden.
    De momento lo mandamos por WhatsApp al teléfono indicado.
    """
    orden = crud_orden_servicio.get_by_id(db, orden_id=orden_id, empresa_id=empresa.id)
    if not orden:
        raise HTTPException(status_code=404, detail="Orden no encontrada")

    if not getattr(orden, "codigo", None):
        raise HTTPException(
            status_code=400,
            detail="La orden no tiene código asignado para generar el QR",
        )

    phone = _normalize_phone(payload.telefono)
    if not phone:
        raise HTTPException(status_code=400, detail="Teléfono inválido")

    # Valor que debe llevar el QR (lo que espera el lector de la cuenta)
    try:
        qr_value = build_access_qr_value(empresa=empresa, orden=orden)
        qr_url = build_operator_qr_url(empresa=empresa, qr_value=qr_value)
    except Exception as e:
        logger.exception("Error construyendo QR de acceso para orden %s", orden_id)
        raise HTTPException(status_code=500, detail="No se pudo construir el QR de acceso") 

    text = (
        "Código QR de acceso para el servicio de limpieza.\n\n"
        "Cuando llegues a la ubicación de la cuenta, abre este enlace y muestra el QR "
        "para que la persona en la cuenta lo pueda escanear:\n"
        f"{qr_url}\n\n"
        "El QR identifica la orden para que la cuenta verifique que eres el equipo correcto."
    )

    ok = True
    detail = "QR enviado al operador correctamente." 
    try:
        send_meta_message(
            empresa=empresa,
            canal="whatsapp",
            to=phone,
            message=text,
        )
    except Exception:
        ok = False
        detail = "Se generó el enlace del QR, pero falló el envío por WhatsApp."
        logger.exception(
            "Error enviando WhatsApp con QR de acceso (orden_id=%s, to=%s)",
            orden_id,
            phone,
        )
    return EnviarQROperadorResponse(
        ok=ok,
        detail=detail,
        to=phone,
        qr_url=qr_url,
    )

@router.post(
    "/{orden_id}/asignar-responsable",
    response_model=OrdenAsignarResponsableResponse,
)
def asignar_responsable_orden(
    orden_id: UUID,
    payload: OrdenAsignarResponsableRequest,
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual),
):
    # 1) Recuperar orden de la empresa
    orden = crud_orden_servicio.get_by_id(db, orden_id, empresa.id)
    if not orden:
        raise HTTPException(status_code=404, detail="Orden no encontrada")

    # 2) Recuperar recurso
    recurso = crud_recurso.get(db, payload.recurso_id)
    if not recurso or recurso.empresa_id != empresa.id:
        raise HTTPException(status_code=400, detail="Recurso no válido para esta empresa")

    # Debe ser persona
    if not getattr(recurso, "es_persona", False):
        raise HTTPException(status_code=400, detail="El recurso seleccionado no es una persona")

    telefono = getattr(recurso, "telefono", None)
    if not telefono:
        raise HTTPException(status_code=400, detail="El recurso no tiene teléfono configurado")

    # 3) Asociar responsable a la orden
    orden.responsable_recurso_id = recurso.id
    db.add(orden)
    db.commit()
    db.refresh(orden)

    # 4) Construir QR y URL para el operador (como en enviar-qr-operador)
    qr_value = build_access_qr_value(empresa=empresa, orden=orden)
    qr_url = build_operator_qr_url(empresa=empresa, qr_value=qr_value)

    # 5) Texto del mensaje (de momento texto libre; luego se puede pasar a plantilla WA)
    codigo = getattr(orden, "codigo", None) or str(orden.id)
    descripcion = getattr(orden, "descripcion", None) or ""
    mensaje = (
        f"Hola {recurso.nombre}, se te ha asignado una nueva orden de servicio.\n\n"
        f"Orden: {codigo}\n"
        f"{descripcion}\n\n"
        "Cuando llegues a la ubicación de la cuenta, abre este enlace y muestra el QR "
        "para que la persona de la cuenta pueda escanearlo:\n"
        f"{qr_url}\n"
    )

    try:
        send_meta_message(
            empresa=empresa,
            canal="whatsapp",
            to=telefono,
            message=mensaje,
        )
        return OrdenAsignarResponsableResponse(
            ok=True,
            detail="Responsable asignado y QR enviado por WhatsApp.",
            to=telefono,
            qr_url=qr_url,
        )
    except Exception:
        logger.exception(
            "Error enviando WhatsApp de asignación (orden_id=%s, recurso_id=%s, to=%s)",
            orden_id,
            recurso.id,
            telefono,
        )
        return OrdenAsignarResponsableResponse(
            ok=False,
            detail="Responsable asignado, pero falló el envío por WhatsApp.",
            to=telefono,
            qr_url=qr_url,
        )


@router.delete("/{orden_id}", status_code=204)
def eliminar_orden_servicio(
    orden_id: UUID = Path(...),
    db: Session = Depends(get_db),
    empresa: Empresa = Depends(get_empresa_actual),
):
    orden = crud_orden_servicio.get_by_id(db, orden_id=orden_id, empresa_id=empresa.id)
    if not orden:
        raise HTTPException(status_code=404, detail="Orden no encontrada")

    if getattr(orden, "asignacion", None):
        crud_servicio_asignado.remove_all_by_orden(db, orden_id=orden_id)

    crud_orden_servicio.remove(db, orden_id=orden_id)


@router.put("/{orden_id}/estado", response_model=OrdenServicioRead)
def cambiar_estado_orden(
    orden_id: UUID = Path(...),
    cambio: OrdenCambioEstado = ...,
    db: Session = Depends(get_db),
    empresa: Empresa = Depends(get_empresa_actual),
    forzar: bool = Query(default=False),
):
    orden = crud_orden_servicio.get_by_id(db, orden_id=orden_id, empresa_id=empresa.id)
    if not orden:
        raise HTTPException(status_code=404, detail="Orden no encontrada")
    tz = SettingsFromDB.get_empresa_timezone(db, empresa.id)

    if cambio.nuevo_estado == EstadoOrden.cancelada:
        if getattr(orden, "asignacion", None):
            crud_servicio_asignado.remove(db, id=orden.asignacion.id)
        return convert_datetimes(
            crud_orden_servicio.set_estado(db, orden_id=orden_id, estado=cambio.nuevo_estado),
            tz,
        )

    if cambio.nuevo_estado == EstadoOrden.reagendada:
        if not (cambio.zona_id and cambio.fecha and cambio.hora_inicio):
            raise HTTPException(status_code=400, detail="Para reagendar debes enviar zona_id, fecha y hora_inicio")

        servicio_ids = [d.servicio_id for d in orden.detalles]

        # >>> NUEVO: coherente con creación: calcular por opción/servicio y usar base
        duracion_total, base_servicio_id, base_opcion_id = _calcular_duracion_orden_por_opcion_o_servicio(
            db, orden.detalles
        )

        if not getattr(orden, "asignacion", None):
            asignacion_simulada = ServicioAsignadoCreate(
                zona_id=cambio.zona_id,
                tipo_servicio_id=base_servicio_id or (servicio_ids[0] if servicio_ids else None),
                opcion_servicio_id=base_opcion_id,
                fecha=cambio.fecha,
                hora_inicio=cambio.hora_inicio,
                duracion_total=duracion_total,
                estado_validacion=EstadoValidacion.valido,
                estado_confirmacion=EstadoConfirmacion.pendiente,
                orden_id=orden.id,
            )
            estado = crud_servicio_asignado.validar_asignacion(
                db=db, empresa_id=empresa.id, asignacion=asignacion_simulada
            )
            if estado == EstadoValidacion.conflicto and not forzar:
                raise HTTPException(status_code=409, detail="Asignación en conflicto. No se puede reagendar sin forzar.")
            asignacion_final = asignacion_simulada.model_copy(update={"estado_validacion": estado})
            crud_servicio_asignado.create(db, obj_in=asignacion_final, empresa_id=empresa.id)

            # EXPANSIÓN POR RECURRENCIA (si el servicio lo define)
            opcion_id = None
            if getattr(orden, "detalles", None):
                detalle0 = orden.detalles[0]
                opcion_id = getattr(detalle0, "opcion_servicio_id", None)

            repetir_cada, fecha_fin_servicio = _obtener_recurrencia_desde_opcion(
                db=db,
                servicio_id=(base_servicio_id or (servicio_ids[0] if servicio_ids else None)),
                opcion_id=opcion_id,
            )

            if repetir_cada > 0:
                expandir_recurrencia_asignacion(
                    db=db,
                    empresa_id=empresa.id,
                    base=asignacion_final,         # usa la base ya validada/creada
                    repetir_cada=repetir_cada,     # N días
                    fecha_fin_servicio=fecha_fin_servicio,
                    forzar=forzar,
                )
        
        else:
            # Mantener el tipo de servicio de la asignación existente,
            # pero pasar la opción que corresponda a ese servicio (si existe en detalles)
            opcion_para_asignacion = None
            for d in orden.detalles:
                if d.servicio_id == orden.asignacion.tipo_servicio_id:
                    opcion_para_asignacion = getattr(d, "opcion_servicio_id", None)
                    break

            actualizar = ServicioAsignadoCreate(
                zona_id=cambio.zona_id,
                tipo_servicio_id=orden.asignacion.tipo_servicio_id,
                opcion_servicio_id=opcion_para_asignacion,
                fecha=cambio.fecha,
                hora_inicio=cambio.hora_inicio,
                duracion_total=duracion_total,
                estado_validacion=orden.asignacion.estado_validacion,
                estado_confirmacion=orden.asignacion.estado_confirmacion,
                orden_id=orden.id,
            )
            estado = crud_servicio_asignado.validar_asignacion(
                db=db,
                empresa_id=empresa.id,
                asignacion=actualizar,
                ignore_asignacion_id=orden.asignacion.id,
            )
            if estado == EstadoValidacion.conflicto and not forzar:
                raise HTTPException(status_code=409, detail="Asignación en conflicto. No se puede reagendar sin forzar.")
            asignacion_final = actualizar.model_copy(update={"estado_validacion": estado})
            crud_servicio_asignado.update(db, db_obj=orden.asignacion, obj_in=asignacion_final)

            # EXPANSIÓN POR RECURRENCIA (si el servicio lo define)
            opcion_id = None
            if getattr(orden, "detalles", None):
                for d in orden.detalles:
                    if d.servicio_id == orden.asignacion.tipo_servicio_id:
                        opcion_id = getattr(d, "opcion_servicio_id", None)
                        break

            repetir_cada, fecha_fin_servicio = _obtener_recurrencia_desde_opcion(
                db=db,
                servicio_id=orden.asignacion.tipo_servicio_id,
                opcion_id=opcion_id,
            )
            
            if repetir_cada > 0:
                expandir_recurrencia_asignacion(
                    db=db,
                    empresa_id=empresa.id,
                    base=asignacion_final,         # usa la base ya validada/actualizada
                    repetir_cada=repetir_cada,
                    fecha_fin_servicio=fecha_fin_servicio,
                    forzar=forzar,
                )
                
        return convert_datetimes(
            crud_orden_servicio.set_estado(db, orden_id=orden_id, estado=cambio.nuevo_estado),
            tz,
        )

    return convert_datetimes(
        crud_orden_servicio.set_estado(db, orden_id=orden_id, estado=cambio.nuevo_estado),
        tz,
    )
