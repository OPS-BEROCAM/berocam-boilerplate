from __future__ import annotations
from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy.orm import Session
from sqlalchemy.exc import OperationalError
from langchain_core.tools import StructuredTool

from app.graph.tools_schemas.orders import (
    UpdateOrdenArgs,
)
from app.schemas.detalle_orden_servicio import DetalleOrdenServicioCreate
from app.schemas.orden_servicio import OrdenServicioUpdate
from app.schemas.servicio_asignado import (
    ServicioAsignadoCreate,
    ServicioAsignadoUpdate,
    EstadoValidacion,
)

from app.crud.orden_servicio import crud_orden_servicio
from app.crud.servicio_asignado import crud_servicio_asignado

# Helpers compartidos
from app.graph.tools_pkg.create_orden_tool import (
    _resolve_servicios_to_detalles,
    _resolve_zona_id,
    _compute_duracion_total,
)


class UpdateOrdenTools:
    def __init__(self, ctx: Dict[str, Any]):
        self.ctx = ctx
        self.log = ctx.get("logger")

    def _update_orden(self, **kw) -> Dict[str, Any]:
        """
        Actualiza una orden EXISTENTE:
        - Si llegan servicios NO VACÍOS, reemplaza los detalles.
        - Si no llegan servicios o llegan VACÍOS, no toca los detalles.
        - Reprograma/crea la asignación (fecha/hora/zona) sin depender de detalles.
        - Commit/refresh explícitos y reintento ante OperationalError.
        """
        db: Session = self.ctx["db"]
        empresa_id: UUID = self.ctx["empresa_id"]

        # Soporta forma {"kwargs": {...}}
        if "kwargs" in kw and isinstance(kw["kwargs"], dict):
            kw = kw["kwargs"]

        args = UpdateOrdenArgs(**kw)

        # --- Exigir orden_id real ---
        if not getattr(args, "orden_id", None):
            return {
                "status": "need_more_data",
                "missing": ["orden_id"],
                "ask_spec": [
                    {"field": "orden_id", "label": "Orden Id", "ask": "¿Orden Id?", "format": "uuid"}
                ],
                "message": "Necesito el ID de la orden a actualizar. Para una reserva nueva, usa create_orden_tool.",
            }

        def _do_update(session: Session) -> Dict[str, Any]:
            # 1) Cargar la orden existente
            orden_exist = crud_orden_servicio.get_by_id(session, args.orden_id, empresa_id)
            if not orden_exist:
                return {"status": "error", "message": "La orden indicada no existe para esta empresa."}

            # 2) Resolver servicios -> detalles (SOLO si args.servicios es una lista NO VACÍA)
            detalles: Optional[List[DetalleOrdenServicioCreate]] = None
            if args.servicios:
                raw = [s.model_dump() for s in args.servicios]
                if len(raw) > 0:
                    resolved = _resolve_servicios_to_detalles(session, empresa_id, raw)
                    if not resolved.get("ok"):
                        return {
                            "status": resolved.get("status", "need_more_data"),
                            "missing": resolved.get("missing", []),
                            "message": resolved.get("message"),
                            "options": resolved.get("options", []),
                        }
                    detalles = resolved["detalles"]  # lista NO vacía
                else:
                    # Si llega [], NO tocar detalles
                    detalles = None

            # 3) Update de la orden
            #    - Si detalles es None -> no tocar detalles (evita borrados accidentales)
            #    - Si detalles tiene elementos -> reemplazar detalles
            need_update_order = (args.observaciones is not None) or (detalles is not None and len(detalles) > 0)
            if need_update_order:
                if detalles is not None and len(detalles) > 0:
                    ord_up = OrdenServicioUpdate(detalles=detalles, observaciones=args.observaciones)
                    if self.log:
                        self.log.info("update_orden_tool: aplicando reemplazo de detalles (%d) + observaciones",
                                      len(detalles))
                else:
                    ord_up = OrdenServicioUpdate(observaciones=args.observaciones)
                    if self.log:
                        self.log.info("update_orden_tool: aplicando solo observaciones (detalles intactos)")
                crud_orden_servicio.update(
                    db=session,
                    obj_in=ord_up,
                    orden_id=orden_exist.id,
                    empresa_id=empresa_id,
                )
            else:
                if self.log:
                    self.log.info("update_orden_tool: sin cambios en orden (ni observaciones ni detalles)")

            # 4) Asignación: actualizar o crear si no existe
            asignacion = crud_servicio_asignado.get_by_orden(session, orden_id=orden_exist.id)

            # Zona (acepta nombre o UUID). Si no se envía, mantenemos la actual si existe.
            zona_id_for_asig = None
            if args.zona is not None:
                zres = _resolve_zona_id(session, empresa_id, args.zona)
                if not zres.get("ok"):
                    return {
                        "status": "need_more_data",
                        "missing": [{"field": "zona", "provided": str(args.zona), "options": zres.get("options", [])}],
                        "message": zres.get("message", "Zona no válida."),
                        "options": zres.get("options", []),
                    }
                zona_id_for_asig = zres["id"]
            elif asignacion:
                zona_id_for_asig = asignacion.zona_id

            # Fecha y hora: si no llegan y existe asignación, se mantienen
            fecha_new = args.fecha or (getattr(asignacion, "fecha", None) if asignacion else None)
            hora_new = args.hora_inicio or (getattr(asignacion, "hora_inicio", None) if asignacion else None)

            # Duración y tipo de servicio:
            # - Si actualizamos detalles, recalculamos duración y primer tipo.
            # - Si no, usamos lo de la asignación existente (o default).
            if detalles is not None and len(detalles) > 0:
                duracion_total = _compute_duracion_total(
                    session, empresa_id, detalles, default_min=int(self.ctx.get("duracion_total_default", 120))
                )
                tipo_servicio_id = detalles[0].servicio_id
            else:
                duracion_total = (
                    getattr(asignacion, "duracion_total", None) if asignacion
                    else int(self.ctx.get("duracion_total_default", 120))
                )
                tipo_servicio_id = getattr(asignacion, "tipo_servicio_id", None)

            # Si no hay asignación y faltan fecha/hora -> necesitamos datos
            if not asignacion and not (fecha_new and hora_new):
                return {
                    "status": "need_more_data",
                    "missing": (["fecha"] if not fecha_new else []) + (["hora_inicio"] if not hora_new else []),
                    "message": "Para crear/actualizar la asignación necesito fecha y hora.",
                }

            if asignacion:
                # Construyo “tmp” para validar, y actualizo preservando estado_confirmacion si el esquema lo requiere
                tmp = ServicioAsignadoCreate(
                    zona_id=zona_id_for_asig or asignacion.zona_id,
                    tipo_servicio_id=tipo_servicio_id or asignacion.tipo_servicio_id,
                    opcion_servicio_id=getattr(asignacion, "opcion_servicio_id", None),
                    fecha=fecha_new or asignacion.fecha,
                    hora_inicio=hora_new or asignacion.hora_inicio,
                    duracion_total=int(duracion_total),
                    estado_validacion=getattr(asignacion, "estado_validacion", EstadoValidacion.valido),
                    estado_confirmacion=getattr(asignacion, "estado_confirmacion", "pendiente"),
                    orden_id=orden_exist.id,
                )
                estado_val = crud_servicio_asignado.validar_asignacion(
                    db=session, empresa_id=empresa_id, asignacion=tmp, ignore_asignacion_id=asignacion.id
                )
                sa_update = ServicioAsignadoUpdate(
                    zona_id=tmp.zona_id,
                    tipo_servicio_id=tmp.tipo_servicio_id,
                    fecha=tmp.fecha,
                    hora_inicio=tmp.hora_inicio,
                    duracion_total=int(duracion_total),
                    estado_validacion=estado_val,
                    # IMPORTANTE: algunos esquemas exigen este campo también en update
                    estado_confirmacion=getattr(asignacion, "estado_confirmacion", "pendiente"),
                )
                asignacion = crud_servicio_asignado.update(db=session, db_obj=asignacion, obj_in=sa_update)
            else:
                tmp = ServicioAsignadoCreate(
                    zona_id=zona_id_for_asig,
                    tipo_servicio_id=tipo_servicio_id,
                    fecha=fecha_new,
                    hora_inicio=hora_new,
                    duracion_total=int(duracion_total),
                    estado_validacion=EstadoValidacion.valido,
                    estado_confirmacion="pendiente",
                    orden_id=orden_exist.id,
                )
                estado_val = crud_servicio_asignado.validar_asignacion(db=session, empresa_id=empresa_id, asignacion=tmp)
                asignacion = crud_servicio_asignado.create(
                    db=session,
                    obj_in=tmp.model_copy(update={"estado_validacion": estado_val}),
                    empresa_id=empresa_id,
                )

            # Confirmación explícita
            session.commit()
            try:
                session.refresh(asignacion)
            except Exception:
                pass

            asignacion_echo = {
                "id": str(asignacion.id),
                "zona_id": str(asignacion.zona_id),
                "tipo_servicio_id": (
                    str(asignacion.tipo_servicio_id) if getattr(asignacion, "tipo_servicio_id", None) else None
                ),
                "fecha": str(asignacion.fecha),
                "hora_inicio": str(asignacion.hora_inicio),
                "duracion_total": int(asignacion.duracion_total),
                "estado_validacion": getattr(asignacion.estado_validacion, "value", str(asignacion.estado_validacion)),
            }

            echo = {
                "orden": {"id": str(orden_exist.id), "observaciones": args.observaciones},
                "asignacion": asignacion_echo,
                "servicios": [
                    {
                        "servicio_id": str(d.servicio_id),
                        "cantidad": d.cantidad,
                        "precio_unitario": d.precio_unitario,
                        "total": d.total,
                    }
                    for d in (detalles or [])
                ],
            }

            if self.log:
                self.log.info(
                    "update_orden_tool: orden=%s asignacion=%s servicios=%d (detalles %s, observaciones=%s)",
                    echo["orden"]["id"],
                    asignacion_echo["id"],
                    len(detalles or []),
                    "actualizados" if (detalles is not None and len(detalles) > 0) else "NO tocados",
                    "set" if args.observaciones is not None else "no",
                )

            return {
                "status": "ok",
                "orden_id": str(orden_exist.id),
                "asignacion_id": str(asignacion.id),
                "echo": echo,
            }

        # ==== ejecución con 1 reintento por caída de conexión ====
        for attempt in range(2):
            try:
                return _do_update(db)
            except OperationalError as e:
                if attempt == 0:
                    if self.log:
                        self.log.warning("update_orden_tool: OperationalError, reintentando una vez… %s", e)
                    try:
                        db.rollback()
                    except Exception:
                        pass
                    try:
                        db.close()
                        if self.ctx.get("engine"):
                            self.ctx["engine"].dispose()
                    except Exception:
                        pass
                    continue
                return {
                    "status": "error",
                    "message": "Conexión a BD perdida al actualizar la reserva. Inténtalo de nuevo.",
                }

    def as_tools(self) -> List[Any]:
        return [
            StructuredTool.from_function(
                name="update_orden_tool",
                description=(
                    "Actualiza una orden EXISTENTE: reemplaza servicios si vienen (y no están vacíos) y/o reprograma la asignación "
                    "(fecha/hora/zona). Incluye commit/refresh explícitos y reintento por desconexión. "
                    "NO usar para crear una reserva nueva (si no tienes orden_id, usa create_orden_tool)."
                ),
                func=self._update_orden,
                args_schema=UpdateOrdenArgs,
                metadata={
                    "write": True,
                    "dedupe": True,
                    "domain": "orders",
                    "allow": [["has_order_id"]],  # guía para el gating/policías si las usas
                    "forbid :"  # guía para el gating/policías si las usas
                    "example_confirm_revise": {
                        "decision": "revise",
                        "tool": "update_orden_tool",
                        "args": {"orden_id": "<uuid>", "fecha": "2025-10-08", "hora_inicio": "09:00"}
                    },
                    "returns": {
                        "status": "ok|need_more_data|error",
                        "orden_id": "UUID",
                        "asignacion_id": "UUID",
                    },
                },
            )
        ]


def build_tools(ctx: Dict[str, Any]) -> List[Any]:
    return UpdateOrdenTools(ctx).as_tools()
