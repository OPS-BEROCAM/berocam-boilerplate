from __future__ import annotations

from typing import Any, Dict, List, Optional, Union
from datetime import date, time, datetime, timedelta
from copy import deepcopy

from pydantic import BaseModel, Field, field_validator, ValidationError
from langchain_core.tools import StructuredTool

from uuid import UUID
from sqlalchemy.orm import Session
from sqlalchemy import update as sa_update, select
from zoneinfo import ZoneInfo
from app.graph.flags import VALID_FLAGS as f

# modelos / crud ya usados en create
from app.models.orden_servicio import OrdenServicio as OrdenServicioModel
from app.models.cuenta import Cuenta
from app.models.direccion import Direccion
from app.models.servicio_asignado import ServicioAsignado as ServicioAsignadoModel
from app.models.detalle_orden_servicio import DetalleOrdenServicio as DetalleOrdenModel
from app.models.servicio import Servicio
from app.models.opcion_servicio import OpcionServicio
from app.crud.servicio_asignado import crud_servicio_asignado
from app.schemas.servicio_asignado import EstadoValidacion, ServicioAsignadoCreate
from app.graph.tools_schemas.orders import UpdateOrdenArgs as StrictUpdateOrdenArgs
from app.crud.session_state import crud_session_state
import re


# =============================================================================
# Helpers
# =============================================================================

def _as_dict(v: Any) -> Dict[str, Any]:
    return v if isinstance(v, dict) else {}


def _to_uuid(v: Any) -> Optional[UUID]:
    try:
        return UUID(str(v))
    except Exception:
        return None


def _coerce_amount(v: Any) -> Optional[float]:
    if v is None:
        return None
    try:
        return float(v)
    except Exception:
        return None


def _is_blank(v: Any) -> bool:
    return v in (None, "", [], {})


def _coerce_date(v: Any) -> Optional[date]:
    if not v:
        return None
    if isinstance(v, date) and not isinstance(v, datetime):
        return v
    if isinstance(v, datetime):
        return v.date()
    s = str(v).strip()
    try:
        return date.fromisoformat(s)
    except Exception:
        pass
    for fmt in ("%Y/%m/%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except Exception:
            pass
    return None


def _coerce_time(v: Any) -> Optional[time]:
    if not v:
        return None
    if isinstance(v, time):
        return v.replace(microsecond=0)
    if isinstance(v, datetime):
        return v.time().replace(microsecond=0)
    s = str(v).strip()
    for fmt in ("%H:%M", "%H:%M:%S"):
        try:
            return datetime.strptime(s, fmt).time().replace(microsecond=0)
        except Exception:
            pass
    return None


def _resolve_zona_id(raw: Any) -> Optional[UUID | str]:
    if not raw:
        return None
    u = _to_uuid(raw)
    return u if u else str(raw)


def _jsonable_date(d: Optional[date]) -> Optional[str]:
    return d.isoformat() if d else None


def _jsonable_time(t: Optional[time]) -> Optional[str]:
    return t.strftime("%H:%M") if t else None


def _normalize_lang_code(raw: Optional[str]) -> str:
    value = str(raw or "").strip().lower()
    if not value:
        return "es"
    return value.split("-", 1)[0].split("_", 1)[0] or "es"


def _resolve_ctx_lang(ctx: Dict[str, Any], refs: Optional[Dict[str, Any]] = None) -> str:
    raw_lang = ctx.get("lang")
    if isinstance(raw_lang, str) and raw_lang.strip():
        return _normalize_lang_code(raw_lang)

    ctx_refs = ctx.get("refs") or {}
    refs_lang = ctx_refs.get("lang")
    if isinstance(refs_lang, str) and refs_lang.strip():
        return _normalize_lang_code(refs_lang)

    if isinstance(refs, dict):
        refs_lang = refs.get("lang")
        if isinstance(refs_lang, str) and refs_lang.strip():
            return _normalize_lang_code(refs_lang)

    session_id = ctx.get("session_id")
    db = ctx.get("db")
    if session_id and db is not None:
        try:
            snap = crud_session_state.get_state(db, session_id) or {}
            snap_lang = str(snap.get("lang") or "").strip()
            if snap_lang:
                return _normalize_lang_code(snap_lang)
        except Exception:
            pass

    return "es"


def _slot_unavailable_message(
    lang: str,
    requested_date: Any,
    requested_time: Any,
    proposal_date: Optional[Any] = None,
    proposal_time: Optional[Any] = None,
) -> str:
    requested = f"{requested_date} {requested_time}"
    if proposal_date is not None and proposal_time is not None:
        proposed = f"{proposal_date} {proposal_time}"
        if lang == "en":
            return (
                f"The requested date and time ({requested}) are not available. "
                f"The first available option is {proposed}."
            )
        if lang == "fr":
            return (
                f"La date et l'heure demandees ({requested}) ne sont pas disponibles. "
                f"La premiere proposition est {proposed}."
            )
        return (
            f"La fecha/hora solicitadas ({requested}) no están disponibles. "
            f"Primera propuesta: {proposed}."
        )

    if lang == "en":
        return (
            f"The requested date and time ({requested}) are not available. "
            "I could not find an available slot in the search range."
        )
    if lang == "fr":
        return (
            f"La date et l'heure demandees ({requested}) ne sont pas disponibles. "
            "Je n'ai trouve aucun creneau disponible dans la plage de recherche."
        )
    return (
        f"La fecha/hora solicitadas ({requested}) no están disponibles. "
        "No encontré hueco en el rango de búsqueda."
    )

def _round_up_to_step(t: time, step_min: int) -> time:
    m = t.hour * 60 + t.minute
    rounded = ((m + step_min - 1) // step_min) * step_min
    hh, mm = divmod(rounded % (24 * 60), 60)
    return time(hh, mm)

def _first_available_slot(
    db: Session,
    empresa_id: UUID,
    orden_id: UUID,
    zona_id: Any,
    tipo_servicio_id: UUID,
    duracion_total: int,
    start_date: date,
    start_time: time,
    step_min: int = 15,
    horizon_days: int = 14,
    work_start: time = time(8, 0),
    work_end: time = time(20, 0),
) -> Optional[tuple[date, time]]:
    t0 = _round_up_to_step(start_time, step_min)

    for day in range(horizon_days):
        d = start_date + timedelta(days=day)
        cur = t0 if day == 0 else work_start
        if cur < work_start:
            cur = work_start

        end_minutes = work_end.hour * 60 + work_end.minute
        cur_minutes = cur.hour * 60 + cur.minute

        while cur_minutes <= end_minutes:
            hh, mm = divmod(cur_minutes, 60)
            cand_time = time(hh, mm)

            cand = ServicioAsignadoCreate(
                zona_id=zona_id,
                tipo_servicio_id=tipo_servicio_id,
                fecha=d,
                hora_inicio=cand_time,
                duracion_total=int(duracion_total),
                estado_validacion=EstadoValidacion.valido,
                estado_confirmacion="pendiente",
                orden_id=orden_id,  # importante: excluir “su propia” orden en la validación
            )
            st = crud_servicio_asignado.validar_asignacion(
                db=db, empresa_id=empresa_id, asignacion=cand
            )
            if st != EstadoValidacion.conflicto:
                return (d, cand_time)

            cur_minutes += step_min

    return None


def _enum_to_str(v: Any) -> Optional[str]:
    """Convierte enums u objetos similares a un string JSON-safe."""
    if v is None:
        return None
    try:
        return v.value  # Enum típico
    except Exception:
        return str(v)


def _servicios_from_cotizacion(cot: Any) -> List[Dict[str, Any]]:
    """Deriva servicios mínimos a partir de una cotización calculada."""
    if not isinstance(cot, dict):
        return []
    # Acepta tanto "lineas" como "servicios_solicitados" (forma típica del pricing AST)
    lineas = cot.get("lineas") or cot.get("servicios_solicitados") or []
    servicios: List[Dict[str, Any]] = []
    for linea in lineas:
        if not isinstance(linea, dict):
            continue
        sid = (
            linea.get("servicio_id")
            or linea.get("id")
            or linea.get("servicio")
            or linea.get("nombre")
        )
        if not sid:
            continue
        opcion_id = (
            linea.get("opcion_servicio_id")
            or linea.get("opcion_id")
            or linea.get("opcion")
        )
        qty_raw = linea.get("cantidad") or 1
        try:
            qty = int(qty_raw)
            if qty <= 0:
                qty = 1
        except Exception:
            qty = 1
        total = linea.get("total")
        try:
            precio_unit = float(total) / float(qty) if total is not None else None
        except Exception:
            precio_unit = total
        servicios.append(
            {
                "servicio_id": sid,
                "opcion_servicio_id": opcion_id,
                "cantidad": qty,
                "precio_unitario": precio_unit if precio_unit not in (None, "") else total,
                "total": total,
                "descripcion": linea.get("mensaje") or linea.get("descripcion") or "",
            }
        )
    return servicios


def _resumen_from_cotizacion(cot: Any) -> Optional[str]:
    """Extrae un resumen legible de la cotización para persistirlo en orden.resumen."""
    if not isinstance(cot, dict):
        return None

    resumen = cot.get("mensaje_resumen")
    if isinstance(resumen, str) and resumen.strip():
        return resumen.strip()

    lineas = cot.get("lineas") or cot.get("servicios_solicitados") or []
    if isinstance(lineas, list):
        for linea in lineas:
            if not isinstance(linea, dict):
                continue
            for k in ("explicacion", "mensaje", "descripcion"):
                val = linea.get(k)
                if isinstance(val, str) and val.strip():
                    return val.strip()
    return None


# --- Normalización de estado (mínimo para encajar con el ENUM real) ---
_ALLOWED_ESTADOS = {"pendiente", "confirmado", "realizado"}
_NORMALIZE_ESTADO = {
    "pendiente": "pendiente",
    "pending": "pendiente",
    "en espera": "pendiente",

    "confirmado": "confirmado",
    "confirmada": "confirmado",
    "confirm": "confirmado",
    "confirmed": "confirmado",
    "aceptado": "confirmado",
    "aceptada": "confirmado",

    "realizado": "realizado",
    "realizada": "realizado",
    "done": "realizado",
    "completed": "realizado",
    "completado": "realizado",
    "completada": "realizado",
}


def _normalize_estado(s: Optional[str]) -> Optional[str]:
    if not s:
        return None
    key = str(s).strip().lower()
    return _NORMALIZE_ESTADO.get(key)


# =============================================================================
# Args schema
# =============================================================================

class UpdateOrdenArgsLoose(BaseModel):
    """
    Actualiza:
      - OrdenServicio: cuenta_id, direccion_id, zona_id, observaciones
      - ServicioAsignado (si existe): fecha, hora_inicio, zona_id, estado_confirmacion
      - Detalle (único) de la orden: servicio_id/cantidad/precio_unitario
    """
    orden_id: Optional[str] = Field(
        default=None,
        description="Identificador de la orden a actualizar (UUID de la orden seleccionada).",
    )

    # Cambios simples (OrdenServicio)
    cuenta: Optional[str] = Field(None, description="Id de la cuenta (si se reasigna)")
    direccion: Optional[str] = Field(None, description="Id de la dirección (si se reasigna)")
    notas: Optional[str] = Field(None, description="Notas/observaciones de la orden")

    # Fechahora (ServicioAsignado)
    fecha: Optional[Union[str, date, datetime]] = Field(None, description="Fecha programada del servicio")
    hora: Optional[Union[str, time, datetime]] = Field(None, description="Hora programada del servicio")

    # Estado (ServicioAsignado.estado_confirmacion)
    estado: Optional[str] = Field(None, description="Nuevo estado (pendiente|confirmado|realizado)")

    # Zona (aplicamos en ambos, OrdenServicio.zona_id y ServicioAsignado.zona_id)
    zona: Optional[Any] = Field(None, description="Zona o id de zona")

    # --- NUEVO: modificación del servicio (único) de la orden ---
    servicio_id: Optional[str] = Field(
        None, description="UUID del nuevo servicio a aplicar en el detalle único de la orden"
    )
    cantidad: Optional[Union[int, float]] = Field(
        None, description="Nueva cantidad para el detalle único"
    )
    precio: Optional[Union[int, float, str]] = Field(
        None, description="Nuevo precio unitario para el detalle único"
    )
    descripcion: Optional[str] = Field(
        None, description="Descripción libre para el detalle (opcional)"
    )

    # Compat heredada (no se usa para persistir detalles aquí)
    servicios: Optional[Union[List[Any], Dict[str, Any], str]] = Field(
        None, description="(Ignorado para persistir; usar servicio_id/cantidad/precio)"
    )
    total: Optional[Union[int, float, str]] = Field(None, description="(Ignorado; se recalcula)")

    cotizacion: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Cotización calculada; si se envía, se toma su primera línea para el detalle (preferida).",
    )

    echo: Optional[Dict[str, Any]] = Field(None, description="Objeto para eco/debug")
    refs: Optional[Dict[str, Any]] = Field(
        default=None, description="Contexto interno (estado del grafo); se inyecta en runtime.", exclude=True
    )

    @field_validator("orden_id", mode="before")
    @classmethod
    def _coerce_orden_id(cls, v: Any) -> Optional[str]:
        """
        Acepta placeholders tipo '<orden_id>' sin romper la validación.
        - None o '' -> None
        - '<orden_id>' o 'orden_id' -> None
        - En otros casos, se normaliza a str recortado.
        """
        if v is None:
            return None
        if isinstance(v, str):
            s = v.strip()
            if not s:
                return None
            if s.startswith("<") or s.endswith(">") or s.lower() in {"<orden_id>", "orden_id"}:
                return None
            return s
        return str(v)


# =============================================================================
# Implementación principal (con persistencia)
# =============================================================================

class UpdateOrdenToolImpl:
    def __init__(self, ctx: Dict[str, Any]):
        self.ctx = ctx
        self.db: Session = ctx["db"]
        self.empresa_id: UUID = ctx["empresa_id"]
        self.log = ctx.get("logger")
        
    def _validate_update_args(
        self, kw: Dict[str, Any]
    ) -> tuple[Optional[Dict[str, Any]], Optional[StrictUpdateOrdenArgs]]:
        """
        Valida con el esquema estricto de negocio (StrictUpdateOrdenArgs)
        cuando hay cambios de agenda/servicios/zona/observaciones.

        Devuelve:
          - (error_payload, None) si hay errores → status=need_more_data.
          - (None, strict_args) si todo está ok.
          - (None, None) si solo se están cambiando cuenta/direccion/estado
            y no aplicamos validación estricta.
        """
        # Cambios de agenda/zona/observaciones (validación estricta).
        has_structured_change = any(
            kw.get(field) not in (None, [], {}, "")
            for field in ("fecha", "hora", "zona", "notas", "observaciones", "cotizacion")
        )
        # Cambios de detalle de servicio (se validan aparte en esta tool).
        has_service_change = any(
            kw.get(field) not in (None, [], {}, "")
            for field in ("servicio_id", "cantidad", "precio", "opcion_servicio_id", "servicios")
        )

        # Si solo se cambia el servicio (sin fecha/hora/zona/observaciones/cotización),
        # no pasamos por el schema estricto; se validará más adelante.
        if not has_structured_change:
            if has_service_change:
                return None, None
            # p.ej. solo cambia cuenta/direccion/estado → dejamos pasar sin schema estricto
            return None, None

        raw = {
            "orden_id": kw.get("orden_id"),
            "fecha": kw.get("fecha"),
            # el schema estricto espera 'hora_inicio'
            "hora_inicio": kw.get("hora") or kw.get("hora_inicio"),
            "zona": kw.get("zona"),
            # mapeamos notas → observaciones de dominio
            "observaciones": kw.get("notas") or kw.get("observaciones"),
            "cotizacion": kw.get("cotizacion"),
        }

        try:
            strict = StrictUpdateOrdenArgs(**raw)
            return None, strict
        except ValidationError as e:
            # Construimos lista de campos problemáticos
            missing: List[str] = []
            for err in e.errors():
                loc = err.get("loc") or ()
                if loc and loc != ("__root__",):
                    missing.append(".".join(str(p) for p in loc))
            missing = sorted(set(missing))

            # Caso especial: cambio de servicio sin cotización ni opción → guiar qué falta
            if not missing:
                if kw.get("servicio_id") and not kw.get("cotizacion") and not kw.get("opcion_servicio_id"):
                    missing = ["cotizacion", "opcion_servicio_id"]

            msg = (
                "Para cambiar el servicio necesito la cotización del nuevo servicio "
                "o al menos la opcion_servicio_id asociada."
                if missing == ["cotizacion", "opcion_servicio_id"]
                else (
                    "Faltan datos o tienen un formato inválido para modificar la orden. "
                    "Revisa los campos indicados e inténtalo de nuevo."
                )
            )

            return {
                "status": "need_more_data",
                "message": msg,
                "missing": missing,
                "raw_errors": e.errors(),
            }, None

    def _apply_detalle_patch_unico(
        self,
        orden: OrdenServicioModel,
        servicio_id: Optional[str],
        cantidad: Optional[Union[int, float]],
        precio: Optional[Union[int, float, str]],
        descripcion: Optional[str],
        opcion_servicio_id: Optional[str],
        updated_fields: List[str],
    ):
        """
        Aplica el cambio sobre el ÚNICO detalle:
          - servicio_id (obligatorio para cambiar servicio)
          - cantidad y precio (opcional, pero si ambos presentes se recalcula total)
        Si no existe detalle, lo crea.
        """
        if (
            servicio_id is None
            and cantidad is None
            and precio is None
            and descripcion is None
            and opcion_servicio_id is None
        ):
            return  # nada que hacer

        # Si se va a cambiar el servicio, valida que exista y sea de la empresa
        svc_uuid = None
        if servicio_id is not None:
            svc_uuid = _to_uuid(servicio_id)
            if not svc_uuid:
                raise ValueError("servicio_id inválido (no es UUID).")
            svc = self.db.get(Servicio, svc_uuid)
            if not svc or getattr(svc, "empresa_id", None) != self.empresa_id or getattr(svc, "activo", True) is False:
                raise ValueError("El servicio indicado no existe, no pertenece a la empresa o está inactivo.")

        # Si se va a cambiar/poner opción, valida que pertenezca al servicio (si lo conocemos)
        opt_uuid = None
        if opcion_servicio_id is not None:
            opt_uuid = _to_uuid(opcion_servicio_id)
            if opt_uuid:
                opt = self.db.get(OpcionServicio, opt_uuid)
                if opt and svc_uuid and opt.servicio_id != svc_uuid:
                    raise ValueError("La opción indicada no pertenece al servicio.")
                # si no hay svc_uuid, se permite (se validará indirectamente)
            else:
                raise ValueError("opcion_servicio_id inválido (no es UUID).")

        # Localiza el primer detalle de la orden
        det = (
            self.db.query(DetalleOrdenModel)
            .filter(DetalleOrdenModel.orden_id == orden.id)
            .order_by(DetalleOrdenModel.id.asc())
            .first()
        )

        # Normaliza precio/cantidad
        precio_unit = _coerce_amount(precio) if precio is not None else None
        qty = None
        if cantidad is not None:
            try:
                qty = int(cantidad) if float(cantidad).is_integer() else float(cantidad)
            except Exception:
                qty = cantidad  # deja pasar tal cual si no convierte

        if det:
            # Actualiza in place
            touched = False
            if svc_uuid is not None and det.servicio_id != svc_uuid:
                det.servicio_id = svc_uuid
                updated_fields.append("detalle.servicio_id")
                touched = True
            if opt_uuid is not None and getattr(det, "opcion_servicio_id", None) != opt_uuid:
                det.opcion_servicio_id = opt_uuid
                updated_fields.append("detalle.opcion_servicio_id")
                touched = True
            if qty is not None and det.cantidad != qty:
                det.cantidad = qty
                updated_fields.append("detalle.cantidad")
                touched = True
            if precio_unit is not None and det.precio_unitario != precio_unit:
                det.precio_unitario = precio_unit
                updated_fields.append("detalle.precio_unitario")
                touched = True
            if descripcion is not None and getattr(det, "descripcion", None) != descripcion:
                det.descripcion = descripcion
                updated_fields.append("detalle.descripcion")
                touched = True

            # Recalcula total si tenemos precio o cantidad nuevos
            if touched and (precio_unit is not None or qty is not None):
                try:
                    q = det.cantidad or 0
                    p = det.precio_unitario or 0.0
                    new_total = float(p) * float(q)
                    if getattr(det, "total", None) != new_total:
                        det.total = new_total
                        updated_fields.append("detalle.total")
                except Exception:
                    pass
        else:
            # No había detalle: crea uno si al menos tenemos servicio_id
            if svc_uuid is None:
                raise ValueError("No existe detalle y no se proporcionó servicio_id para crearlo.")
            q = qty if qty is not None else 1
            p = precio_unit if precio_unit is not None else 0.0
            tot = None
            try:
                tot = float(p) * float(q)
            except Exception:
                pass

            det = DetalleOrdenModel(
                orden_id=orden.id,
                servicio_id=svc_uuid,
                cantidad=q,
                precio_unitario=p,
                total=tot,
                descripcion=descripcion,
                opcion_servicio_id=opt_uuid,
            )
            self.db.add(det)
            updated_fields.extend(
                [
                    "detalle.created",
                    "detalle.servicio_id",
                    "detalle.cantidad",
                    "detalle.precio_unitario",
                    "detalle.total",
                ]
            )
            if descripcion:
                updated_fields.append("detalle.descripcion")
            if opt_uuid:
                updated_fields.append("detalle.opcion_servicio_id")

        # Devuelve el servicio_id final (para actualizar asignación)
        return getattr(det, "servicio_id", svc_uuid)

    def run(
        self,
        orden_id: Optional[str] = None,
        cuenta: Optional[str] = None,
        direccion: Optional[str] = None,
        estado: Optional[str] = None,
        notas: Optional[str] = None,
        fecha: Optional[Union[str, date, datetime]] = None,
        hora: Optional[Union[str, time, datetime]] = None,
        servicios: Optional[Union[List[Any], Dict[str, Any], str]] = None,  # ignorado para persistir
        zona: Optional[Any] = None,
        total: Optional[Union[int, float, str]] = None,  # ignorado (se recalcula)
        echo: Optional[Dict[str, Any]] = None,
        cotizacion: Optional[Dict[str, Any]] = None,
        refs: Optional[Dict[str, Any]] = None,

        # NUEVOS
        servicio_id: Optional[str] = None,
        cantidad: Optional[Union[int, float]] = None,
        precio: Optional[Union[int, float, str]] = None,
        descripcion: Optional[str] = None,
        opcion_servicio_id: Optional[str] = None,
    ) -> Dict[str, Any]:

        # Empaquetamos todo en un dict para validación
        kw = {
            "orden_id": orden_id,
            "cuenta": cuenta,
            "direccion": direccion,
            "estado": estado,
            "notas": notas,
            "fecha": fecha,
            "hora": hora,
            "servicios": servicios,
            "zona": zona,
            "total": total,
            "echo": echo,
            "cotizacion": cotizacion,
            "servicio_id": servicio_id,
            "cantidad": cantidad,
            "precio": precio,
            "descripcion": descripcion,
            "opcion_servicio_id": opcion_servicio_id,
            "refs": refs,
        }

        # Si llega una cotización parcial, complétala con la cotización seleccionada.
        cotizacion = kw.get("cotizacion")
        if isinstance(cotizacion, dict):
            ctx_refs = kw.get("refs") or self.ctx.get("refs") or {}
            sel_ctx = ctx_refs.get("selected_ctx") if isinstance(ctx_refs, dict) else {}
            cot_ctx = (sel_ctx or {}).get("selected_quotation") or ctx_refs.get("last_quotation") if isinstance(ctx_refs, dict) else {}
            base = deepcopy(cot_ctx) if isinstance(cot_ctx, dict) else {}
            # Prioriza la entrada del usuario/LLM, sin perder campos canónicos del contexto.
            for k, v in cotizacion.items():
                if not _is_blank(v):
                    base[k] = v

            lineas_in = base.get("servicios_solicitados")
            if not isinstance(lineas_in, list):
                lineas_in = []
            lineas_ctx = cot_ctx.get("servicios_solicitados") if isinstance(cot_ctx, dict) else []
            if not isinstance(lineas_ctx, list):
                lineas_ctx = []

            # Si no hay líneas, construye una mínima y luego se completa con contexto.
            if not lineas_in:
                sid = base.get("servicio_id") or kw.get("servicio_id")
                qty = base.get("cantidad") or kw.get("cantidad") or 1
                precio = base.get("precio") or kw.get("precio")
                total_line = base.get("total")
                if _is_blank(total_line) and not _is_blank(precio):
                    try:
                        total_line = float(precio) * float(qty)
                    except Exception:
                        total_line = precio
                lineas_in = [{
                    "servicio_id": sid,
                    "cantidad": qty,
                    "total": total_line,
                    "mensaje": base.get("descripcion") or kw.get("descripcion") or "",
                }]

            lineas_norm: List[Dict[str, Any]] = []
            for i, raw_line in enumerate(lineas_in):
                if not isinstance(raw_line, dict):
                    continue
                ctx_line: Dict[str, Any] = {}
                if lineas_ctx:
                    cand = lineas_ctx[i] if i < len(lineas_ctx) else lineas_ctx[0]
                    if isinstance(cand, dict):
                        ctx_line = cand

                line = deepcopy(ctx_line)
                for k, v in raw_line.items():
                    if not _is_blank(v):
                        line[k] = v

                if _is_blank(line.get("servicio_id")):
                    sid = base.get("servicio_id") or kw.get("servicio_id")
                    if not _is_blank(sid):
                        line["servicio_id"] = sid

                qty = line.get("cantidad") or line.get("quantity") or kw.get("cantidad") or 1
                try:
                    qty = int(float(qty))
                    if qty <= 0:
                        qty = 1
                except Exception:
                    qty = 1
                line["cantidad"] = qty

                if _is_blank(line.get("opcion_servicio_id")):
                    op_id = (
                        ctx_line.get("opcion_servicio_id")
                        or ctx_line.get("opcion_id")
                        or base.get("opcion_servicio_id")
                        or kw.get("opcion_servicio_id")
                    )
                    if not _is_blank(op_id):
                        line["opcion_servicio_id"] = op_id

                total_line = line.get("total")
                if _is_blank(total_line):
                    if len(lineas_in) == 1 and not _is_blank(base.get("total")):
                        total_line = base.get("total")
                if _is_blank(total_line):
                    precio = line.get("precio_unitario")
                    if _is_blank(precio):
                        precio = line.get("precio") or kw.get("precio") or base.get("precio")
                    if not _is_blank(precio):
                        try:
                            total_line = float(precio) * float(qty)
                        except Exception:
                            total_line = precio
                if not _is_blank(total_line):
                    line["total"] = total_line

                if _is_blank(line.get("mensaje")) and _is_blank(line.get("descripcion")):
                    msg = (
                        base.get("descripcion")
                        or kw.get("descripcion")
                        or ctx_line.get("mensaje")
                        or ctx_line.get("descripcion")
                    )
                    if not _is_blank(msg):
                        line["mensaje"] = msg

                lineas_norm.append(line)

            if lineas_norm:
                base["servicios_solicitados"] = lineas_norm

            if _is_blank(base.get("total")):
                try:
                    if lineas_norm:
                        first_total = lineas_norm[0].get("total")
                        if not _is_blank(first_total):
                            base["total"] = first_total
                except Exception:
                    pass
            if _is_blank(base.get("currency")):
                base["currency"] = cot_ctx.get("currency") if isinstance(cot_ctx, dict) else None
            if _is_blank(base.get("currency")):
                base["currency"] = "DOP"

            kw["cotizacion"] = base
            cotizacion = base

        # Si no viene cotizacion/servicios pero hay una cotización seleccionada en refs, úsala
        if not kw.get("cotizacion") and not kw.get("servicios"):
            ctx_refs = kw.get("refs") or self.ctx.get("refs") or {}
            sel_ctx = ctx_refs.get("selected_ctx") if isinstance(ctx_refs, dict) else {}
            cot_ctx = (
                (sel_ctx or {}).get("selected_quotation")
                or ctx_refs.get("last_quotation")
            )
            if cot_ctx:
                kw["cotizacion"] = cot_ctx
                cotizacion = cot_ctx

        desc_from_quote = None

        # Si viene una cotización y no hay servicios explícitos, derivamos su primera línea
        if not kw.get("servicios") and cotizacion:
            servicios_from_quote = _servicios_from_cotizacion(cotizacion)
            if servicios_from_quote:
                kw["servicios"] = servicios_from_quote
                first_desc = servicios_from_quote[0].get("descripcion") if isinstance(servicios_from_quote[0], dict) else None
                if first_desc:
                    desc_from_quote = first_desc

        # Si hay cotización/servicios, usa la primera línea como valores por defecto
        # para servicio/opción/cantidad/precio/descripcion cuando no se enviaron explícitamente.
        if isinstance(kw.get("servicios"), list) and kw["servicios"]:
            first = kw["servicios"][0] if isinstance(kw["servicios"][0], dict) else None
            if first:
                if servicio_id is None and first.get("servicio_id"):
                    servicio_id = first.get("servicio_id")
                    kw["servicio_id"] = servicio_id
                if opcion_servicio_id is None and first.get("opcion_servicio_id"):
                    opcion_servicio_id = first.get("opcion_servicio_id")
                    kw["opcion_servicio_id"] = opcion_servicio_id
                if cantidad is None and first.get("cantidad") is not None:
                    cantidad = first.get("cantidad")
                    kw["cantidad"] = cantidad
                if precio is None:
                    precio_cot = first.get("precio_unitario")
                    if precio_cot is None:
                        precio_cot = first.get("total")
                    if precio_cot is not None:
                        precio = precio_cot
                        kw["precio"] = precio
                if descripcion is None and first.get("descripcion"):
                    descripcion = first.get("descripcion")
                    kw["descripcion"] = descripcion

        # Forzar que la descripción coincida con la cotización si existe, para mantener el formato rico
        if desc_from_quote:
            kw["descripcion"] = desc_from_quote
            descripcion = desc_from_quote

        # Bloqueo: si se cambia de servicio pero no hay cotización ni opción asociada,
        # obliga a pasar primero por la tool de pricing.
        precio_val = _coerce_amount(kw.get("precio"))
        if kw.get("servicio_id") and (precio_val is None or precio_val <= 0) and not (
            kw.get("cotizacion") or kw.get("opcion_servicio_id") or kw.get("servicios")
        ):
            return {
                "status": "need_more_data",
                "message": "Antes de actualizar el servicio calcula la cotización con `crear_cotizacion_tool` (o envía la opcion_servicio_id).",
                "missing": ["cotizacion", "opcion_servicio_id"],
            }

        # Validación con schema estricto (solo si hay cambios de agenda/servicios/zona/obs)
        error_payload, strict = self._validate_update_args(kw)
        if error_payload is not None:
            return error_payload

        if strict is not None:
            # Si el schema estricto ha validado algo, usamos SUS valores
            if strict.orden_id is not None:
                orden_id = str(strict.orden_id)
                kw["orden_id"] = orden_id

            # Reprogramación / zona / observaciones
            if strict.fecha is not None:
                fecha = strict.fecha
                kw["fecha"] = fecha
            if strict.hora_inicio is not None:
                hora = strict.hora_inicio
                kw["hora"] = hora
            if strict.zona is not None:
                zona = strict.zona
                kw["zona"] = zona
            if strict.observaciones is not None:
                notas = strict.observaciones
                kw["notas"] = notas

        out: Dict[str, Any] = {
            "status": "ok",
            "kind": "update_orden",
            "orden_id": orden_id,
            "updated_fields": [],
            "echo": echo or {},
        }

        # ---- Validación temprana de orden_id
        oid = _to_uuid(orden_id) if orden_id else None
        if not oid:
            return {
                "status": "need_more_data",
                "message": (
                    "Falta la orden que quieres modificar. "
                    "Primero selecciona una orden y pásame su `orden_id`."
                ),
                "missing": ["orden_id"],
            }

        # ---- Cargar orden
        orden = self.db.get(OrdenServicioModel, oid)
        if not orden or getattr(orden, "empresa_id", None) != self.empresa_id:
            return {"status": "error", "message": "La orden no existe o no pertenece a la empresa."}

        updated_fields: List[str] = []

        # ---- Cambios en OrdenServicio
        if cuenta is not None:
            cid = _to_uuid(cuenta)
            if not cid:
                return {"status": "need_more_data", "message": "cuenta inválida", "missing": ["cuenta.id"]}
            cli = self.db.get(Cuenta, cid)
            if not cli or cli.empresa_id != self.empresa_id:
                return {"status": "error", "message": "La cuenta no existe o no pertenece a la empresa."}
            orden.cuenta_id = cid
            updated_fields.append("cuenta_id")

        if direccion is not None:
            did = _to_uuid(direccion)
            if not did:
                return {"status": "need_more_data", "message": "direccion inválida", "missing": ["direccion.id"]}
            dc = self.db.get(Direccion, did)
            if not dc or dc.empresa_id != self.empresa_id:
                return {"status": "error", "message": "La dirección no existe o no pertenece a la empresa."}
            orden.direccion_id = did
            updated_fields.append("direccion_id")

        if notas is not None:
            orden.observaciones = str(notas)
            updated_fields.append("observaciones")

        if zona is not None:
            z = _resolve_zona_id(zona)
            orden.zona_id = z
            updated_fields.append("zona_id")

        # ---- Normalizar estado (antes de tocar asignación)
        estado_conf = None
        if isinstance(estado, str) and estado.strip():
            estado_conf = _normalize_estado(estado)
            if not estado_conf:
                return {
                    "status": "need_more_data",
                    "message": "Estado no válido. Usa uno de: pendiente, confirmado o realizado.",
                    "options": sorted(_ALLOWED_ESTADOS),
                }

        # ---- Preparar datos programados (validación fuerte de formato)
        invalid_fields: List[str] = []
        fecha_prog: Optional[date] = None
        hora_prog: Optional[time] = None

        if fecha is not None:
            fecha_prog = _coerce_date(fecha)
            if fecha_prog is None:
                invalid_fields.append("fecha")

        if hora is not None:
            hora_prog = _coerce_time(hora)
            if hora_prog is None:
                invalid_fields.append("hora")

        if invalid_fields:
            return {
                "status": "need_more_data",
                "message": (
                    "Los siguientes campos tienen un formato inválido: "
                    + ", ".join(invalid_fields)
                    + ". Usa fecha en formato 'YYYY-MM-DD' o 'DD/MM/YYYY' "
                    + "y hora en formato 'HH:MM' o 'HH:MM:SS'."
                ),
                "missing": invalid_fields,
            }

        zona_id_asig = _resolve_zona_id(zona) if zona is not None else None

        # ---- Cambiar/crear el detalle ÚNICO (servicio_id/cantidad/precio/descripcion)
        new_tipo_servicio_id = None
        try:
            new_tipo_servicio_id = self._apply_detalle_patch_unico(
                orden=orden,
                servicio_id=servicio_id,
                cantidad=cantidad,
                precio=precio,
                descripcion=descripcion,
                opcion_servicio_id=opcion_servicio_id,
                updated_fields=updated_fields,
            )
        except ValueError as e:
            return {"status": "need_more_data", "message": str(e)}

        # Si llega una cotización, usa su resumen como fuente de verdad textual.
        resumen_quote = _resumen_from_cotizacion(cotizacion)
        if isinstance(resumen_quote, str) and resumen_quote.strip():
            resumen_quote = resumen_quote.strip()
            if getattr(orden, "resumen", None) != resumen_quote:
                orden.resumen = resumen_quote
                if "orden.resumen" not in updated_fields:
                    updated_fields.append("orden.resumen")

        # ---- Cambios en ServicioAsignado (fecha/hora/zona/estado + tipo_servicio_id si cambió)
        asign = None
        assign_read_failed = False
        try:
            asign = crud_servicio_asignado.get_by_orden(self.db, orden_id=orden.id)
        except LookupError as e:
            assign_read_failed = True
            out.setdefault("warnings", []).append(
                f"No se pudo leer la asignación por un valor inválido almacenado en BD ({e}). "
                f"Normaliza estado_confirmacion a uno de: {', '.join(sorted(_ALLOWED_ESTADOS))}."
            )
        except Exception as e:
            assign_read_failed = True
            out.setdefault("warnings", []).append(f"No se pudo leer la asignación: {e}")

        if asign:
            touched_asig = False
            start_utc_changed = False
            if fecha_prog is not None:
                asign.fecha = fecha_prog
                updated_fields.append("asignacion.fecha")
                touched_asig = True
            if hora_prog is not None:
                asign.hora_inicio = hora_prog
                updated_fields.append("asignacion.hora_inicio")
                touched_asig = True
            if zona_id_asig is not None:
                asign.zona_id = zona_id_asig
                updated_fields.append("asignacion.zona_id")
                touched_asig = True
            if estado_conf is not None:
                asign.estado_confirmacion = estado_conf
                updated_fields.append("asignacion.estado_confirmacion")
                touched_asig = True
            if new_tipo_servicio_id is not None and getattr(asign, "tipo_servicio_id", None) != new_tipo_servicio_id:
                asign.tipo_servicio_id = new_tipo_servicio_id
                updated_fields.append("asignacion.tipo_servicio_id")
                touched_asig = True
            # Recalcular start_utc si cambió fecha u hora
            if touched_asig and (fecha_prog is not None or hora_prog is not None):
                try:
                    from datetime import datetime as _dt, time as _time
                    tzinfo = self.ctx.get("timezone") or self.ctx.get("tz")
                    if tzinfo:
                        try:
                            from zoneinfo import ZoneInfo as _ZI
                            tzinfo = _ZI(str(tzinfo))
                        except Exception:
                            tzinfo = None
                    target_date = fecha_prog or getattr(asign, "fecha", None)
                    target_time = hora_prog or getattr(asign, "hora_inicio", None)
                    if target_date and target_time:
                        if isinstance(target_time, _time):
                            t = target_time
                        else:
                            t = _coerce_time(target_time)
                        dt_local = _dt.combine(target_date, t or _time(0, 0))
                        if tzinfo:
                            dt_local = dt_local.replace(tzinfo=tzinfo)
                            start_utc_val = dt_local.astimezone(ZoneInfo("UTC"))
                        else:
                            start_utc_val = dt_local
                        asign.start_utc = start_utc_val
                        start_utc_changed = True
                        updated_fields.append("asignacion.start_utc")
                except Exception:
                    pass
            # Si se reprograma, refresca el resumen textual de la orden (si existe)
            if touched_asig and isinstance(getattr(orden, "resumen", None), str):
                resumen = orden.resumen
                if fecha_prog is not None:
                    # Sustituye la fecha en el patrón "Fecha servicio: '<fecha>'"
                    resumen = re.sub(
                        r"(Fecha servicio:\s*')[^']*(')",
                        rf"\g<1>{fecha_prog.isoformat()}\g<2>",
                        resumen,
                    )
                if hora_prog is not None:
                    # Si el resumen incluye hora con formato HH:MM o HH:MM:SS
                    resumen = re.sub(
                        r"(Hora(?: inicio)?:\s*')[^']*(')",
                        rf"\g<1>{hora_prog.isoformat() if isinstance(hora_prog, time) else str(hora_prog)}\g<2>",
                        resumen,
                    )
                orden.resumen = resumen
                if "orden.resumen" not in updated_fields:
                    updated_fields.append("orden.resumen")

            # Solo validamos disponibilidad si cambió algo que afecta a agenda/capacidad
            # (fecha/hora/zona/tipo_servicio). Cambiar solo "estado" NO debe bloquear.
            if touched_asig:
                touched_schedule = any(
                    x in updated_fields
                    for x in (
                        "asignacion.fecha",
                        "asignacion.hora_inicio",
                        "asignacion.zona_id",
                        "asignacion.tipo_servicio_id",
                    )
                )

                if touched_schedule:
                    try:
                        val = crud_servicio_asignado.validar_asignacion(
                            self.db, empresa_id=self.empresa_id, asignacion=asign
                        )

                        if val == EstadoValidacion.conflicto:
                            # Propuesta a partir del slot "objetivo" (ya aplicado al objeto asign)
                            target_date = asign.fecha
                            target_time = asign.hora_inicio
                            target_zona = asign.zona_id
                            target_tipo = asign.tipo_servicio_id
                            dur = getattr(asign, "duracion_total", None) or int(
                                self.ctx.get("duracion_total_default", 120)
                            )

                            proposal = _first_available_slot(
                                db=self.db,
                                empresa_id=self.empresa_id,
                                orden_id=orden.id,
                                zona_id=target_zona,
                                tipo_servicio_id=target_tipo,
                                duracion_total=int(dur),
                                start_date=target_date,
                                start_time=target_time,
                                step_min=int(self.ctx.get("slot_step_minutes", 15)),
                                horizon_days=int(self.ctx.get("slot_search_days", 14)),
                            )

                            try:
                                self.db.rollback()  # NO persistir nada
                            except Exception:
                                pass

                            lang = _resolve_ctx_lang(self.ctx, kw.get("refs"))
                            if proposal:
                                p_date, p_time = proposal
                                return {
                                    "status": "need_more_data",
                                    "missing": ["fecha", "hora"],
                                    "message": _slot_unavailable_message(
                                        lang,
                                        target_date,
                                        target_time.strftime("%H:%M"),
                                        p_date,
                                        p_time.strftime("%H:%M"),
                                    ),
                                    "propuesta": {
                                        "fecha": p_date.isoformat(),
                                        "hora": p_time.strftime("%H:%M"),
                                    },
                                }

                            return {
                                "status": "need_more_data",
                                "missing": ["fecha", "hora"],
                                "message": _slot_unavailable_message(
                                    lang,
                                    target_date,
                                    target_time.strftime("%H:%M"),
                                ),
                            }

                        # OK: guardamos estado_validacion
                        asign.estado_validacion = (
                            val if isinstance(val, EstadoValidacion) else EstadoValidacion.valido
                        )
                    except Exception:
                        pass

        else:
            # Fallback UPDATE directo si hay enum inválido o no se pudo leer
            if assign_read_failed and any(
                x is not None
                for x in (fecha_prog, hora_prog, zona_id_asig, estado_conf, new_tipo_servicio_id)
            ):
                patch: Dict[str, Any] = {}
                if fecha_prog is not None:
                    patch["fecha"] = fecha_prog
                if hora_prog is not None:
                    patch["hora_inicio"] = hora_prog
                if zona_id_asig is not None:
                    patch["zona_id"] = zona_id_asig
                if estado_conf is not None:
                    patch["estado_confirmacion"] = estado_conf
                if new_tipo_servicio_id is not None:
                    patch["tipo_servicio_id"] = new_tipo_servicio_id
                if patch:
                    # Validación de disponibilidad ANTES de tocar la BD (bloqueante)
                    schedule_keys = {"fecha", "hora_inicio", "zona_id", "tipo_servicio_id"}
                    if schedule_keys.intersection(patch.keys()):
                        base = self.db.execute(
                            select(
                                ServicioAsignadoModel.zona_id,
                                ServicioAsignadoModel.tipo_servicio_id,
                                ServicioAsignadoModel.duracion_total,
                                ServicioAsignadoModel.fecha,
                                ServicioAsignadoModel.hora_inicio,
                            ).where(ServicioAsignadoModel.orden_id == orden.id)
                        ).first()

                        if base:
                            base_zona, base_tipo, base_dur, base_fecha, base_hora = base
                            target_date = patch.get("fecha") or base_fecha
                            target_time = patch.get("hora_inicio") or base_hora
                            target_zona = patch.get("zona_id") or base_zona
                            target_tipo = patch.get("tipo_servicio_id") or base_tipo
                            dur = base_dur or int(self.ctx.get("duracion_total_default", 120))

                            cand = ServicioAsignadoCreate(
                                zona_id=target_zona,
                                tipo_servicio_id=target_tipo,
                                fecha=target_date,
                                hora_inicio=target_time,
                                duracion_total=int(dur),
                                estado_validacion=EstadoValidacion.valido,
                                estado_confirmacion="pendiente",
                                orden_id=orden.id,
                            )
                            st = crud_servicio_asignado.validar_asignacion(
                                db=self.db, empresa_id=self.empresa_id, asignacion=cand
                            )

                            if st == EstadoValidacion.conflicto:
                                proposal = _first_available_slot(
                                    db=self.db,
                                    empresa_id=self.empresa_id,
                                    orden_id=orden.id,
                                    zona_id=target_zona,
                                    tipo_servicio_id=target_tipo,
                                    duracion_total=int(dur),
                                    start_date=target_date,
                                    start_time=target_time,
                                    step_min=int(self.ctx.get("slot_step_minutes", 15)),
                                    horizon_days=int(self.ctx.get("slot_search_days", 14)),
                                )

                                try:
                                    self.db.rollback()
                                except Exception:
                                    pass

                                lang = _resolve_ctx_lang(self.ctx, kw.get("refs"))
                                if proposal:
                                    p_date, p_time = proposal
                                    return {
                                        "status": "need_more_data",
                                        "missing": ["fecha", "hora"],
                                        "message": _slot_unavailable_message(
                                            lang,
                                            target_date,
                                            target_time.strftime("%H:%M"),
                                            p_date,
                                            p_time.strftime("%H:%M"),
                                        ),
                                        "propuesta": {
                                            "fecha": p_date.isoformat(),
                                            "hora": p_time.strftime("%H:%M"),
                                        },
                                    }

                                return {
                                    "status": "need_more_data",
                                    "missing": ["fecha", "hora"],
                                    "message": _slot_unavailable_message(
                                        lang,
                                        target_date,
                                        target_time.strftime("%H:%M"),
                                    ),
                                }

                    # Si no hay conflicto, ya sí aplicamos UPDATE
                    res = self.db.execute(
                        sa_update(ServicioAsignadoModel)
                        .where(ServicioAsignadoModel.orden_id == orden.id)
                        .values(**patch)
                    )
                    if res.rowcount and res.rowcount > 0:
                        if "fecha" in patch:
                            updated_fields.append("asignacion.fecha")
                        if "hora_inicio" in patch:
                            updated_fields.append("asignacion.hora_inicio")
                        if "zona_id" in patch:
                            updated_fields.append("asignacion.zona_id")
                        if "estado_confirmacion" in patch:
                            updated_fields.append("asignacion.estado_confirmacion")
                        if "tipo_servicio_id" in patch:
                            updated_fields.append("asignacion.tipo_servicio_id")
                    else:
                        out.setdefault("warnings", []).append(
                            "No existe asignación asociada a la orden o no se pudo actualizar por clave. "
                            "Crea o normaliza la asignación antes de reprogramar."
                        )

        if not updated_fields:
            missing: List[str] = []
            # Si no llegó ninguna cotización/servicio/opción, guía al LLM a pedirlos
            if not (cotizacion or servicio_id or opcion_servicio_id or servicios):
                missing.extend(["cotizacion", "servicio_id", "opcion_servicio_id"])

            return {
                "status": "need_more_data",
                "message": (
                    "Debes indicar algún cambio real (cotización/servicio, fecha/hora, zona u observaciones)."
                    if missing
                    else "No se proporcionaron campos a actualizar."
                ),
                "missing": missing or ["cambio"],
            }

        # ---- Persistencia
        try:
            self.db.commit()
            try:
                self.db.refresh(orden)
                if asign:
                    self.db.refresh(asign)
            except Exception:
                pass
        except Exception as e:
            try:
                self.db.rollback()
            except Exception:
                pass
            return {"status": "error", "message": f"Fallo al confirmar la transacción: {e}"}

        out["updated_fields"] = updated_fields
        out["orden_ctx"] = {
            "orden_id": str(orden.id),
            "cuenta_id": str(getattr(orden, "cuenta_id", "")),
            "direccion_id": str(getattr(orden, "direccion_id", "")),
            "zona_id": str(getattr(orden, "zona_id", "") or ""),
            "observaciones": getattr(orden, "observaciones", None),
            "resumen": getattr(orden, "resumen", None),
            "asignacion": {
                "fecha": _jsonable_date(getattr(asign, "fecha", None)) if asign else None,
                "hora_inicio": _jsonable_time(getattr(asign, "hora_inicio", None)) if asign else None,
                "zona_id": str(getattr(asign, "zona_id", "") or "") if asign else None,
                "estado_confirmacion": _enum_to_str(
                    getattr(asign, "estado_confirmacion", None)
                )
                if asign
                else None,
                "estado_validacion": _enum_to_str(
                    getattr(asign, "estado_validacion", None)
                )
                if asign
                else None,
                "tipo_servicio_id": str(getattr(asign, "tipo_servicio_id", "") or "")
                if asign
                else None,
            }
            if asign
            else None,
        }
        return out


# =============================================================================
# Builder
# =============================================================================

def build_tools(ctx: Dict[str, Any]) -> List[Any]:
    impl = UpdateOrdenToolImpl(ctx)

    edu_description = (
        "ENTITY=orden. Actualiza una orden existente; NO crea órdenes nuevas.\n"
        "\n"
        "CUÁNDO USARLA:\n"
        "- Cuando el usuario quiera modificar una orden ya seleccionada en el contexto.\n"
        "- Requiere SIEMPRE `orden_id`, que debes tomar de `llm_ctx.views.order.order_list`.\n"
        "\n"
        "CAMPOS QUE PUEDES MODIFICAR:\n"
        "1) Datos básicos de la orden (OrdenServicio):\n"
        "   - `cuenta`: UUID de la nueva cuenta (si se reasigna).\n"
        "   - `direccion`: UUID de la nueva dirección (si se reasigna).\n"
        "   - `notas`: observaciones/nota interna de la orden.\n"
        "   - `zona`: id de zona o nombre exacto de la zona.\n"
        "\n"
        "2) Agenda y estado del servicio (ServicioAsignado):\n"
        "   - `fecha`: fecha programada (YYYY-MM-DD o DD/MM/YYYY).\n"
        "   - `hora`: hora programada (HH:MM o HH:MM:SS).\n"
        "   - `estado`: nuevo estado de confirmación (pendiente | confirmado | realizado).\n"
        "     Puedes usar sinónimos como 'pending', 'confirmed', 'done'; la tool los normaliza.\n"
        "\n"
        "3) Detalle de servicio (UN único detalle principal):\n"
        "   - Preferida: enviar `cotizacion` (salida de la tool de pricing); se usará su PRIMERA línea como detalle.\n"
        "   - Opción rápida (si no hay cotización): `servicio_id`, `cantidad`, `precio`, `descripcion`.\n"
        "     * `servicio_id`: UUID del servicio o nombre exacto del catálogo.\n"
        "     * `cantidad`: número de unidades (entero o flotante).\n"
        "     * `precio`: precio unitario; si también existe `total`, el sistema recalcula.\n"
        "     * `descripcion`: texto libre del detalle.\n"
        "   - Opción estructurada (solo si no hay cotización): enviar una lista `servicios` con el MISMO formato que en la tool de creación\n"
        "     (`DetalleServicioIn`: servicio_id, cantidad, precio_unitario, total, descripcion). La tool tomará el\n"
        "     PRIMER elemento de la lista y lo aplicará como detalle único.\n"
        "\n"
        "REGLAS IMPORTANTES:\n"
        "A) Siempre debes pasar `orden_id`. Si falta, la tool devolverá `status=need_more_data` con `missing=['orden_id']`.\n"
        "B) Si solo quieres cambiar cuenta, dirección o estado, puedes enviar únicamente esos campos; la tool NO exigirá\n"
        "   fecha/servicios/zona.\n"
        "C) Si quieres reprogramar (fecha/hora), cambiar la zona o modificar servicios mediante la lista `servicios`, entonces\n"
        "   la tool validará internamente los datos con un esquema estricto. Si algo es inválido o falta, devolverá\n"
        "   `status=need_more_data` con la lista de `missing`.\n"
        "D) Si la llamada no incluye ningún cambio real (sin servicios, sin fecha/hora, sin zona, sin notas), la tool devolverá\n"
        "   `status=already_current` y NO debes decir que has modificado nada.\n"
        "E) Respuesta:\n"
        "   - `status=ok`: la orden se ha actualizado correctamente. Revisa `updated_fields` para saber qué ha cambiado.\n"
        "   - `status=already_current`: no había cambios que aplicar.\n"
        "   - `status=need_more_data`: faltan datos o hay formato inválido; usa `missing` y/o `options` para preguntar.\n"
        "   - `status=error`: error de servidor o de integridad; informa al usuario y no repitas la acción sin cambios.\n"
        "\n"
        "NO uses esta tool para crear una orden nueva: para eso debes usar la tool de creación de orden."
    )

    tool = StructuredTool.from_function(
        func=impl.run,
        name="actualizar_orden_tool",
        description=edu_description,
        args_schema=UpdateOrdenArgsLoose,
    )

    tool.metadata = {
        "write": True,
        "confirmation": "Runtime",
        "allow": [[f.USR_HAS_DATA_CONTACT, f.ORDER_SELECTED]],
        "policies": [],
        "returns": {
            "status": "ok|already_current|need_more_data|error",
            "updated_fields": "list de campos modificados (cuenta_id, direccion_id, asignacion.fecha, etc.)",
            "orden_ctx": "resumen de la orden y asignación tras aplicar los cambios",
        },
        "intent_object": "actualizar:orden",
        "allowed_procedures": ["actualizar:orden", "actualizar:orden:ejecutar"],
        "final_flags": "",
    }
    return [tool]
