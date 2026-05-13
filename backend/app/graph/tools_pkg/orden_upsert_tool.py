from __future__ import annotations
from typing import Any, Dict, List, Optional, Union
from langchain_core.tools import StructuredTool
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from uuid import UUID, uuid4
from traceback import format_exc
from uuid import UUID
from datetime import datetime, date as _ddate, time as _dtime, timedelta
from pydantic import BaseModel, ValidationError, model_validator, ConfigDict, Field      

from app.graph.tools_schemas.drafts import OrdenDraft
from app.graph.tools_schemas.orders import CreateOrdenArgs
from app.graph.flags import VALID_FLAGS as f

# ==== helpers mínimos que usaban los dos archivos ====
import re
from datetime import datetime, date as ddate, time as dtime
from zoneinfo import ZoneInfo

# Wrapper público derivado del modelo interno para exponerlo al LLM
class PublicCreateOrdenArgs(CreateOrdenArgs):
    model_config = ConfigDict(extra="ignore")

    # El LLM NO debe pasar cotizacion; se tomará del contexto seleccionado.
    cotizacion: Optional[Any] = Field(default=None, exclude=True)

    empresa_id: Optional[str] = Field(
        default=None,
        exclude=True,
        description="Inyectado por el runtime; no lo debe aportar el LLM.",
    )
    why: Optional[str] = Field(
        default=None,
        description="Motivo técnico de la operación (para logs / auditoría interna).",
    )

# CRUD / Schemas (create)
from sqlalchemy.exc import IntegrityError
from app.schemas.cuenta import CuentaConContactoCreate
from app.schemas.direccion import DireccionCreate
from app.schemas.detalle_orden_servicio import DetalleOrdenServicioCreate
from app.schemas.orden_servicio import OrdenServicioCreate
from app.schemas.contacto import ContactoCreate
from app.schemas.servicio_asignado import ServicioAsignadoCreate, EstadoValidacion
from app.crud.contacto import crud_contacto
from app.crud.cuenta import crud_cuenta
from app.crud.direccion import crud_direccion
from app.crud.orden_servicio import crud_orden_servicio
from app.crud.servicio_asignado import crud_servicio_asignado
from app.models.orden_servicio import OrdenServicio as OrdenServicioModel
from app.models.zona_geografica import ZonaGeografica
from app.models.servicio import Servicio
from app.models.opcion_servicio import OpcionServicio
from app.models.cuenta import Cuenta
from app.models.direccion import Direccion
from app.models.empresa import Empresa
from app.services.qr_utils import build_access_qr_value, build_reader_url
from app.services.meta_service import send_meta_message
from app.crud.session_state import crud_session_state

from app.helpers.email import notify_operadores_orden_creada
from app.helpers.scheduled_confirmation import schedule_pre_confirmation_on_create

from app.utils.utils import send_email
from app.utils.logger import logger
def _jsonable(o):
    """Convierte objetos no-JSON (date, time, datetime, UUID) a str; recursivo en dict/list."""
    if o is None:
        return None
    if isinstance(o, (UUID, _ddate, _dtime, datetime)):
        return str(o)
    if isinstance(o, list):
        return [_jsonable(x) for x in o]
    if isinstance(o, dict):
        return {k: _jsonable(v) for k, v in o.items()}
    return o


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
            logger.exception("[orden_upsert_tool] Error resolving language from session_state")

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


def _servicios_from_cotizacion(cot: Any) -> List[Dict[str, Any]]:
    """
    Convierte una cotización (dict) en líneas de servicios mínimas para persistir.
    Usa total como precio unitario si no hay otra referencia y asume cantidad=1.
    """
    if not isinstance(cot, dict):
        return []

    # Alineación con la salida real de `crear_cotizacion_tool` (pricing_ast_tool):
    # las líneas vienen en `servicios_solicitados`.
    lineas = (
        cot.get("lineas")
        or cot.get("servicios_solicitados")
        or cot.get("servicios")
        or []
    )

    default_servicio_id = cot.get("servicio_id")

    servicios: List[Dict[str, Any]] = []
    for linea in lineas:
        if not isinstance(linea, dict):
            continue
        sid = (
            linea.get("servicio_id")
            or default_servicio_id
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
        qty_raw = linea.get("cantidad") or linea.get("quantity") or 1
        try:
            qty = int(qty_raw)
            if qty <= 0:
                qty = 1
        except Exception:
            qty = 1

        total = (
            linea.get("total")
            if linea.get("total") not in (None, "")
            else linea.get("total_line")
        )
        try:
            unit = float(total) / float(qty) if total is not None else None
        except Exception:
            unit = total

        servicios.append(
            {
                "servicio_id": sid,
                "opcion_servicio_id": opcion_id,
                "cantidad": qty,
                "precio_unitario": unit if unit not in (None, "") else total,
                "total": total,
                "descripcion": (
                    linea.get("explicacion")
                    or linea.get("mensaje")
                    or linea.get("descripcion")
                    or linea.get("descripcion_opcion")
                    or ""
                ),
            }
        )
    return servicios
# --------------------------------------


# ===== args_schema permisivo para aceptar str o dict en cuenta/dirección =====
class CreateOrdenArgsLoose(BaseModel):
    """Args ‘loose’ para facilitar al LLM.
    IMPORTANTE (para el LLM):
      - Agenda SIEMPRE en `orden.fecha` (YYYY-MM-DD) y `orden.hora_inicio` (HH:MM/HH:MM:SS).
      - NO pongas fecha/hora dentro de `servicios`.
      - `cuenta` y `direccion` DEBEN incluir `id` (UUID) cuando estén disponibles.
      - Debe haber ≥1 servicio con `servicio_id` y `cantidad`.
    """
    # Aceptar claves extra sin fallar (StructuredTool puede pasar extras)
    model_config = ConfigDict(extra='allow')
    # Usamos este esquema más estricto solo para describir el catálogo (no para validar la tool)
    __catalog_schema__ = CreateOrdenArgs
    
    cuenta: Union[str, Dict[str, Any]] = Field(
        ...,
        description="Cuenta de facturación seleccionada (incluye `id`).",
    )
    direccion: Union[str, Dict[str, Any]] = Field(
        ...,
        description="Dirección seleccionada (incluye `id`).",
    )
    # aceptar también str además de dict
    orden: Union[Dict[str, Any], str] = Field(
        ...,
        description="Bloque orden (fecha/hora/observaciones).",
    )
    # aceptar lista de dicts/strings, un dict suelto o un string suelto
    servicios: Union[
        List[Union[Dict[str, Any], str]], Dict[str, Any], str
    ] = Field(
        ...,
        description="Servicios (≥1) con id/nombre y cantidad/precio.",
    )
    #confirmado: bool = Field(False,  description="Obligatorio incluirlo siempre en el payload.") 
    refs: Optional[dict[str, Any]] = Field(default=None, exclude=True)
 
                       

    @model_validator(mode="before")
    @classmethod
    def _normalize_input(cls, v: Any) -> Any:
        """Normaliza entradas muy sueltas para que pasen la validación del schema."""
        if not isinstance(v, dict):
            return v
        data = dict(v)

        # === ALIAS top-level comunes (account_id/address_id/service_id/area_m2/price/payment_condition) ===
        account_id = data.pop("account_id", None) or data.pop("cuenta_id", None)
        address_id = data.pop("address_id", None) or data.get("direccion_id")
        if account_id and not data.get("cuenta"):
            data["cuenta"] = {"id": str(account_id)}
        if address_id and not data.get("direccion"):
            data["direccion"] = {"id": str(address_id)}

        sid = (
            data.pop("service_id", None)
            or data.pop("servicio_id", None)
            or data.pop("service", None)
            or data.pop("service_name", None)
        )
        area = data.pop("area_m2", None) or data.pop("area", None) or data.pop("metros2", None)
        precio_total = (
            data.pop("price", None)
            or data.get("precio")
            or data.get("importe")
            or data.get("total")
        )
        if sid and not data.get("servicios"):
            item: Dict[str, Any] = {"servicio_id": sid}
            if area is not None:
                try:
                    item["cantidad"] = int(float(area))
                except Exception:
                    item["cantidad"] = 1
            else:
                item["cantidad"] = 1
            if precio_total is not None:
                tot = _coerce_amount(precio_total)
                if tot is not None:
                    item["total"] = tot
                    try:
                        a = float(item.get("cantidad") or 0)
                        if a > 0:
                            item["precio_unitario"] = round(tot / a, 2)
                    except Exception:
                        pass
            data["servicios"] = [item]

        # --- orden: si llega como string, úsalo como observaciones
        o = data.get("orden")
        if isinstance(o, str) and o.strip():
            data["orden"] = {"observaciones": o.strip()}

        # Condición de pago → metodo_pago (y también observaciones, para compatibilidad)
        pay_cond = data.pop("payment_condition", None) or data.pop("condicion_pago", None)
        if pay_cond:
            o2 = data.setdefault("orden", {})
            if not isinstance(o2, dict):
                o2 = {}
                data["orden"] = o2
            # Si el LLM ya puso metodo_pago, no lo pisamos
            if not o2.get("metodo_pago"):
                o2["metodo_pago"] = str(pay_cond).strip()
            # Además lo dejamos anotado en observaciones
            obs = (o2.get("observaciones") or "").strip()
            note = f"Condición de pago: {pay_cond}".strip()
            if note:
                o2["observaciones"] = (obs + ("\n" if obs else "") + note).strip()

        # Alias top-level para resumen y cotizacion si vinieran sueltos
        resumen_top = data.pop("resumen", None)
        cotizacion_top = data.pop("cotizacion", None)
        if resumen_top is not None or cotizacion_top is not None:
            o2 = data.setdefault("orden", {})
            if not isinstance(o2, dict):
                o2 = {}
                data["orden"] = o2
            if resumen_top is not None and not o2.get("resumen"):
                o2["resumen"] = resumen_top
            if cotizacion_top is not None and not o2.get("cotizacion"):
                o2["cotizacion"] = cotizacion_top
                # Si no hay servicios, derivarlos de la cotización
                if not data.get("servicios"):
                    servs_from_quote = _servicios_from_cotizacion(cotizacion_top)
                    if servs_from_quote:
                        data["servicios"] = servs_from_quote

        # --- servicios:
        #   - si llega string -> [{"servicio_id": <str>, "cantidad": 1}]
        #   - si llega dict   -> [dict]
        #   - si llega lista  -> mapear strings a dicts mínimos
        s = data.get("servicios")
        servs_norm: List[Dict[str, Any]] = []

        if isinstance(s, str) and s.strip():
            servs_norm = [{"servicio_id": s.strip(), "cantidad": 1}]
        elif isinstance(s, dict):
            d = dict(s)
            if "servicio_id" not in d:
                # tolera alias básicos
                d["servicio_id"] = d.get("id") or d.get("servicio") or d.get("nombre")
            d.setdefault("cantidad", d.get("habitaciones", 1) or 1)
            servs_norm = [d]
        elif isinstance(s, list):
            for it in s:
                if isinstance(it, str):
                    servs_norm.append({"servicio_id": it.strip(), "cantidad": 1})
                elif isinstance(it, dict):
                    d = dict(it)
                    if "servicio_id" not in d:
                        d["servicio_id"] = d.get("id") or d.get("servicio") or d.get("nombre")
                    d.setdefault("cantidad", d.get("habitaciones", 1) or 1)
                    servs_norm.append(d)

        if servs_norm:
            data["servicios"] = servs_norm

        # Validaciones mínimas: obligar a tener cuenta/dirección/orden/servicios con id
        if not data.get("cuenta"):
            raise ValueError("Falta cuenta con id.")
        if isinstance(data.get("cuenta"), dict) and not data["cuenta"].get("id"):
            raise ValueError("Falta cuenta.id en la entrada.")

        if not data.get("direccion"):
            raise ValueError("Falta dirección con id.")
        if isinstance(data.get("direccion"), dict) and not data["direccion"].get("id"):
            raise ValueError("Falta direccion.id en la entrada.")

        if not data.get("orden"):
            raise ValueError("Falta bloque orden con fecha/hora.")

        if not data.get("servicios"):
            raise ValueError("Debes indicar al menos un servicio.")

        # Validar que cada servicio traiga descripcion y total
        for s in data.get("servicios") or []:
            if isinstance(s, dict):
                if not s.get("descripcion"):
                    raise ValueError("Cada servicio debe incluir descripcion.")
                if s.get("total") in (None, ""):
                    raise ValueError("Cada servicio debe incluir total.")

        return data

class SendAccessReaderArgs(BaseModel):
    """
    Argumentos para enviar a la cuenta el enlace al lector de QR de acceso.
    Debes pasar la orden ya creada (orden_id).
    """
    orden_id: UUID = Field(..., description="ID de la orden de servicio ya creada.")

def _coerce_date(v):
    if isinstance(v, ddate):
        return v
    if isinstance(v, str) and v.strip():
        s = v.strip()
        # Soportar ISO completo (p.ej. 2025-10-24T10:00:00-04:00 o con 'Z')
        if "T" in s or s.endswith("Z"):
            try:
                return datetime.fromisoformat(s.replace("Z", "+00:00")).date()
            except Exception:
                pass
        for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
            try:
                return datetime.strptime(s, fmt).date()
            except Exception:
                pass
    return None


def _coerce_time(v):
    if isinstance(v, dtime):
        return v.replace(microsecond=0)
    if isinstance(v, str) and v.strip():
        s = v.strip()

        # 0) Hora ISO suelta con posible offset o 'Z' (e.g., "11:00:00-04:00", "11:00Z")
        try:
            t = dtime.fromisoformat(s.replace("Z", "+00:00"))
            return t.replace(microsecond=0, tzinfo=None)
        except Exception:
            pass

        # 1) Datetime ISO completo → tomar solo la hora (e.g., "2025-10-24T11:00:00-04:00")
        if "T" in s or s.endswith("Z"):
            try:
                dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
                return dt.time().replace(microsecond=0, tzinfo=None)
            except Exception:
                pass

        # 2) HH:MM o HH:MM:SS
        for fmt in ("%H:%M", "%H:%M:%S"):
            try:
                return datetime.strptime(s, fmt).time().replace(microsecond=0)
            except Exception:
                pass

        # 3) Formatos con AM/PM (e.g., "11 a.m.", "11 am", "11:30 pm")
        m = re.match(r"^\s*(\d{1,2})(?::(\d{2}))?\s*(a\.?m\.?|p\.?m\.?)\s*$", s, re.I)
        if m:
            h = int(m.group(1))
            mi = int(m.group(2) or 0)
            ampm = m.group(3).lower()
            if ampm.startswith("p") and h < 12:
                h += 12
            if ampm.startswith("a") and h == 12:
                h = 0
            return dtime(hour=h, minute=mi)

    return None


def _coerce_amount(v: Any) -> Optional[float | int]:
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return v
    s = str(v)
    m = re.search(r"(\d+(?:[.,]\d{1,2})?)", s)
    if not m:
        return None
    num = m.group(1)
    if "," in num and "." in num:
        if num.rfind(",") > num.rfind("."):
            num = num.replace(".", "").replace(",", ".")
        else:
            num = num.replace(",", "")
    elif "," in num:
        num = num.replace(".", "").replace(",", ".")
    else:
        num = num.replace(",", "")
    try:
        val = float(num)
        return int(val) if val.is_integer() else val
    except Exception:
        return None


# ===========================================================
# ============ CÓDIGO ORIGINAL DE CREATE (helpers) ==========
# ===========================================================
def _normalize_phone(s: Optional[str]) -> Optional[str]:
    if not s:
        return None
    return "".join(ch for ch in str(s) if ch.isdigit())


def _normalize_str(s: Optional[str]) -> Optional[str]:
    return s.strip().lower() if isinstance(s, str) else None


def _ctx_email_phone(ctx: Dict[str, Any]) -> tuple[Optional[str], Optional[str]]:
    email = None
    telefono = None
    views = ctx.get("views") or {}
    user_view = views.get("user") or {}
    email = user_view.get("email") or email
    telefono = user_view.get("telefono") or telefono
    uctx = ctx.get("user_ctx") or {}
    email = uctx.get("email") or email
    telefono = uctx.get("telefono") or telefono
    email = email.strip() if isinstance(email, str) and email.strip() else None
    telefono = _normalize_phone(telefono)
    return email, telefono

def _channel_hint_from_ctx(ctx: Dict[str, Any]) -> Optional[str]:
    """
    Intenta deducir el canal de contratación a partir del contexto.
    Devuelve algo como 'whatsapp' o 'web' o None si no se puede.
    """
    try:
        raw = (
            ctx.get("entry_channel")
            or ctx.get("channel")
            or ctx.get("canal")
            or (ctx.get("entrypoint") or {}).get("channel")
        )
    except Exception:
        raw = None

    if not raw:
        return None

    s = str(raw).lower().strip()
    if s in {"whatsapp", "wa", "wp", "whastapp"}:
        return "whatsapp"
    if s in {"web", "site", "widget"}:
        return "web"
    if s in {"instagram", "ig"}:
        return "instagram"
    if s in {"facebook", "fb", "messenger"}:
        return "facebook"
    return s or None


def _best_match_address_id_from_views(ctx: Dict[str, Any], raw: str) -> Optional[str]:
    try:
        if not raw or not raw.strip():
            return None
        query = _normalize_str(raw) or ""
        address_view = (ctx.get("views") or {}).get("address") or {}
        items = address_view.get("address_list") or []
        best_id = None
        best_score = 0
        for it in items:
            text = _normalize_str(it.get("text") or "") or ""
            if not text:
                continue
            if query in text:
                score = len(query)
            elif text in query:
                score = len(text)
            else:
                common = sum(1 for w in query.split() if w and w in text)
                score = common
            if score > best_score:
                best_score = score
                best_id = it.get("id")
        return best_id
    except Exception:
        return None


def _parse_street_and_number(raw: str) -> tuple[Optional[str], Optional[int]]:
    if not isinstance(raw, str):
        return (None, None)
    s = raw.strip()
    m = re.match(r"^\s*([^\d,]+?)[, ]+\s*(\d{1,5})\s*$", s)
    if m:
        return m.group(1).strip(), int(m.group(2))
    m = re.match(r"^\s*([^\d]+?)\s+(\d{1,5})\s*$", s)
    if m:
        return m.group(1).strip().strip(","), int(m.group(2))
    return (None, None)


def _pre_normalize_incoming(kw: Dict[str, Any], ctx: Dict[str, Any]) -> Dict[str, Any]:
    data = dict(kw or {})

    # Permitimos pasar address_id / direccion_id o direccion como string, pero sin generar draft
    if "address_id" in data and data.get("address_id") and not data.get("direccion"):
        data["direccion"] = {"id": data["address_id"]}
        data.pop("address_id", None)
    if "direccion_id" in data and data.get("direccion_id"):
        data["direccion"] = {"id": data["direccion_id"]}
        data.pop("direccion_id", None)

    # cuenta: permitir cuenta_id uuid o nombre
    if "cuenta_id" in data and data.get("cuenta_id") and not data.get("cuenta"):
        data["cuenta"] = {"id": data["cuenta_id"]}
        data.pop("cuenta_id", None)

    c = data.get("cuenta")
    if isinstance(c, str) and c.strip():
        if _is_uuid_like(c):
            data["cuenta"] = {"id": c.strip()}
        else:
            # Si llega un texto, lo dejamos como objeto mínimo para preview; no generamos draft
            data["cuenta"] = {"nombre": c.strip()}

    # direccion: permitir uuid directo o heurística por texto
    d = data.get("direccion")
    if isinstance(d, str) and d.strip():
        raw = d.strip()
        if _is_uuid_like(raw):
            data["direccion"] = {"id": raw}
        else:
            match_id = _best_match_address_id_from_views(ctx, raw)
            if match_id:
                data["direccion"] = {"id": match_id}
            else:
                calle, numero = _parse_street_and_number(raw)
                payload: Dict[str, Any] = {}
                if calle:
                    payload["calle"] = calle
                if numero is not None:
                    payload["numero_calle"] = numero
                data["direccion"] = payload if payload else {"etiqueta": raw}

    # alias top-level de servicio suelto: service_id / service / service_name + area_m2 + price
    if not data.get("servicios"):
        sid_top = (
            data.pop("service_id", None)
            or data.pop("servicio_id", None)
            or data.pop("service", None)
            or data.pop("service_name", None)
        )
        if sid_top:
            area = data.pop("area_m2", None) or data.pop("area", None) or data.pop("metros2", None)
            price = data.pop("price", None) or data.get("precio") or data.get("importe") or data.get("total")
            item: Dict[str, Any] = {"servicio_id": sid_top, "cantidad": 1}
            if area is not None:
                try:
                    item["cantidad"] = int(float(area))
                except Exception:
                    pass
            if price is not None:
                tot = _coerce_amount(price)
                if tot is not None:
                    item["total"] = tot
                    try:
                        a = float(item.get("cantidad") or 0)
                        if a > 0:
                            item["precio_unitario"] = round(tot / a, 2)
                    except Exception:
                        pass
            data["servicios"] = [item]

    srv = data.get("servicios")
    if isinstance(srv, str) and srv.strip():
        data["servicios"] = [{"servicio_id": srv.strip(), "cantidad": 1}]
    elif isinstance(srv, list):
        norm = []
        for it in srv:
            if isinstance(it, str):
                norm.append({"servicio_id": it.strip(), "cantidad": 1})
            elif isinstance(it, dict):
                norm.append(it)
        if norm:
            data["servicios"] = norm

        o = data.get("orden")
        if isinstance(o, str) and o.strip():
            data["orden"] = {"observaciones": o.strip()}

        data.setdefault("orden", {})
        # Condición de pago → metodo_pago y observaciones (alias)
        pay_cond2 = data.pop("payment_condition", None) or data.pop("condicion_pago", None)
        if pay_cond2:
            if not data["orden"].get("metodo_pago"):
                data["orden"]["metodo_pago"] = str(pay_cond2).strip()
            obs = (data["orden"].get("observaciones") or "").strip()
            note = f"Condición de pago: {pay_cond2}".strip()
            if note:
                data["orden"]["observaciones"] = (obs + ("\n" if obs else "") + note).strip()

        # Alias top-level para RESUMEN suelto (NO mover la cotización estructurada aquí)
        resumen_top = data.pop("resumen", None)
        if resumen_top is not None:
            o2 = data.setdefault("orden", {})
            if not isinstance(o2, dict):
                o2 = {}
                data["orden"] = o2
            if not o2.get("resumen"):
                o2["resumen"] = resumen_top

        # Si tenemos cotizacion estructurada (dict) y no hay servicios,
        # derivar servicios de esa cotización
        if isinstance(data.get("cotizacion"), dict) and not data.get("servicios"):
            servs_from_quote = _servicios_from_cotizacion(data["cotizacion"])
            if servs_from_quote:
                data["servicios"] = servs_from_quote


    if "fecha" in data or "hora_inicio" in data or any(
        k in data for k in ("zona", "zona_id", "zona_nombre")
    ):
        data.setdefault("orden", {})
        if data.get("fecha"):
            data["orden"]["fecha"] = data.pop("fecha")
        if data.get("hora_inicio"):
            data["orden"]["hora_inicio"] = data.pop("hora_inicio")
        if data.get("zona_id") or data.get("zona"):
            data["orden"]["zona"] = data.get("zona_id") or data.get("zona")
            data.pop("zona_id", None)
            data.pop("zona", None)
        if data.get("zona_nombre"):
            data["orden"]["zona"] = data.pop("zona_nombre")

    if data.get("hora") and not data.get("hora_inicio"):
        data.setdefault("orden", {})
        data["orden"]["hora_inicio"] = data.pop("hora")

    if isinstance(data.get("orden"), dict):
        o = data["orden"]
        if o.get("hora") and not o.get("hora_inicio"):
            o["hora_inicio"] = o.pop("hora")

    # >>> NUEVO: si orden.fecha viene como ISO con hora embebida, separar en fecha + hora_inicio
    if isinstance(data.get("orden"), dict):
        o = data["orden"]
        fch = o.get("fecha")
        if isinstance(fch, str) and (("T" in fch) or fch.endswith("Z")) and not o.get("hora_inicio"):
            try:
                dt = datetime.fromisoformat(fch.replace("Z", "+00:00"))
                o["fecha"] = dt.date()
                o["hora_inicio"] = dt.time().replace(microsecond=0, tzinfo=None)
            except Exception:
                pass
    # <<< FIN NUEVO

    if isinstance(data.get("orden"), dict) and not data.get("servicios"):
        o = data["orden"]
        if "servicios" in o and o["servicios"] is not None:
            norm = []
            for it in o["servicios"] or []:
                if isinstance(it, str):
                    norm.append({"servicio_id": it.strip(), "cantidad": 1})
                elif isinstance(it, dict):
                    sid = (
                        it.get("servicio_id")
                        or it.get("id")
                        or it.get("servicio")
                        or it.get("nombre")
                    )
                    pu = it.get("precio_unitario")
                    if pu is None:
                        pu = it.get("precio") or it.get("importe")
                    if isinstance(pu, str):
                        pu = _coerce_amount(pu)
                    tot = it.get("total") or it.get("costo") or it.get("importe_total")
                    if isinstance(tot, str):
                        tot = _coerce_amount(tot)
                    opcion_id = (
                        it.get("opcion_servicio_id")
                        or it.get("opcion_id")
                        or it.get("opcion")
                    )
                    desc = (
                        it.get("descripcion")
                        or it.get("mensaje")
                        or it.get("explicacion")
                        or it.get("descripcion_opcion")
                    )
                    norm.append(
                        {
                            "servicio_id": sid,
                            "cantidad": int(
                                it.get("cantidad") or it.get("habitaciones") or 1
                            ),
                            "descripcion": desc,
                            "opcion_servicio_id": opcion_id,
                            "precio_unitario": pu,
                            "total": tot,
                        }
                    )
            if norm:
                data["servicios"] = norm
        elif "servicio" in o and o["servicio"] is not None:
            svc = o["servicio"]
            if isinstance(svc, list):
                out = []
                for s in svc:
                    if isinstance(s, str):
                        out.append({"servicio_id": s.strip(), "cantidad": 1})
                    else:
                        sid = (
                            s.get("servicio_id")
                            or s.get("nombre")
                            or s.get("id")
                            or s.get("servicio")
                        )
                        out.append(
                            {
                                "servicio_id": sid,
                                "cantidad": int(
                                    s.get("cantidad") or s.get("habitaciones") or 1
                                ),
                            }
                        )
                data["servicios"] = out
            elif isinstance(svc, dict):
                sid = (
                    svc.get("servicio_id")
                    or svc.get("nombre")
                    or svc.get("id")
                    or svc.get("servicio")
                )
                data["servicios"] = [
                    {
                        "servicio_id": sid,
                        "cantidad": int(
                            svc.get("cantidad") or svc.get("habitaciones") or 1
                        ),
                    }
                ]
            else:
                data["servicios"] = [{"servicio_id": str(svc), "cantidad": 1}]

    if isinstance(data.get("orden"), dict):
        o = data["orden"]
        precio_global = o.get("precio") or o.get("importe") or o.get("precio_total")
        if precio_global and isinstance(data.get("servicios"), list) and data["servicios"] and data["servicios"]:
            monto = _coerce_amount(precio_global)
            if monto is not None:
                for s in data["servicios"]:
                    if isinstance(s, dict) and not any(
                        (k in s and s[k] not in (None, ""))
                        for k in ("precio_unitario", "precio", "importe")
                    ):
                        s["precio_unitario"] = monto
        # Último recurso: derivar servicios desde una cotización anidada
        if not data.get("servicios") and o.get("cotizacion"):
            servs_from_quote = _servicios_from_cotizacion(o.get("cotizacion"))
            if servs_from_quote:
                data["servicios"] = servs_from_quote

    # Inyectar cotización desde el contexto si no vino en el payload
    if not data.get("cotizacion"):
        refs_n=ctx.get("refs", {}) or {}
        sel_ctx = dict(refs_n.get("selected_ctx") or {})
        quote = sel_ctx.get("selected_quotation")
        if quote:
            data["cotizacion"] = quote

    return data


def _is_uuid_like(v) -> bool:
    if isinstance(v, UUID):
        return True
    try:
        UUID(str(v))
        return True
    except Exception:
        return False


def _to_uuid(v) -> Optional[UUID]:
    if isinstance(v, UUID):
        return v
    try:
        return UUID(str(v))
    except Exception:
        return None


# ------- helpers mínimos añadidos (reusando tu lógica antigua) -------

def _as_dict(x):
    try:
        if hasattr(x, "model_dump"):
            return x.model_dump(mode="json")
        if hasattr(x, "dict"):
            return x.dict()
    except Exception:
        pass
    return x if isinstance(x, dict) else {}


def _resolve_servicios_to_detalles(
    db: Session, empresa_id: UUID, raw_servicios: List[Dict[str, Any]]
) -> Dict[str, Any]:
    suggestions_q = (
        db.query(Servicio.nombre)
        .filter(Servicio.empresa_id == empresa_id, Servicio.activo == True)
        .order_by(Servicio.nombre.asc())
        .limit(12)
    )
    name_suggestions = [row[0] for row in suggestions_q.all()]

    if not raw_servicios:
        return {
            "ok": False,
            "status": "need_more_data",
            "missing": ["orden.servicios"],
            "message": "Faltan servicios. Indica al menos un servicio (id o nombre) y su precio/cantidad.",
            "options": name_suggestions,
        }

    detalles: List[DetalleOrdenServicioCreate] = []
    missing: List[Dict[str, Any]] = []

    for i, item in enumerate(raw_servicios):
        raw_sid = (
            item.get("servicio_id")
            or item.get("id")
            or item.get("servicio")
            or item.get("nombre")
        )
        sid_uuid: Optional[UUID] = None
        opcion_uuid: Optional[UUID] = None

        if _is_uuid_like(raw_sid):
            sid_uuid = _to_uuid(raw_sid)
        else:
            name = (str(raw_sid or "")).strip()
            if name:
                hit = (
                    db.query(Servicio)
                    .filter(
                        Servicio.empresa_id == empresa_id,
                        Servicio.activo == True,
                        func.lower(Servicio.nombre) == func.lower(name),
                    )
                    .first()
                )
                if not hit:
                    hit = (
                        db.query(Servicio)
                        .filter(
                            Servicio.empresa_id == empresa_id,
                            Servicio.activo == True,
                            Servicio.nombre.ilike(f"%{name}%"),
                        )
                        .first()
                    )
                if hit:
                    sid_uuid = hit.id
        raw_opcion = (
            item.get("opcion_servicio_id")
            or item.get("opcion_id")
            or item.get("opcion")
        )
        if raw_opcion:
            # Preferimos UUID directo; si viene nombre, intentamos resolver dentro del servicio.
            if _is_uuid_like(raw_opcion):
                opcion_uuid = _to_uuid(raw_opcion)
            elif sid_uuid:
                opt_name = str(raw_opcion).strip()
                if opt_name:
                    opt = (
                        db.query(OpcionServicio)
                        .filter(
                            OpcionServicio.servicio_id == sid_uuid,
                            OpcionServicio.activo == True,
                            func.lower(OpcionServicio.descripcion) == func.lower(opt_name),
                        )
                        .first()
                    )
                    if not opt:
                        opt = (
                            db.query(OpcionServicio)
                            .filter(
                                OpcionServicio.servicio_id == sid_uuid,
                                OpcionServicio.activo == True,
                                OpcionServicio.descripcion.ilike(f"%{opt_name}%"),
                            )
                            .first()
                        )
                    if opt:
                        opcion_uuid = opt.id

        if not sid_uuid:
            missing.append(
                {
                    "field": f"servicios[{i}].servicio_id",
                    "provided": str(raw_sid),
                    "options": name_suggestions,
                }
            )
            continue

        precio_unitario = (
            item.get("precio_unitario")
            if item.get("precio_unitario") is not None
            else (item.get("precio") or item.get("importe"))
        )
        if isinstance(precio_unitario, str):
            precio_unitario = _coerce_amount(precio_unitario)

        total = item.get("total") or item.get("costo") or item.get("importe_total")
        if isinstance(total, str):
            total = _coerce_amount(total)

        detalles.append(
            DetalleOrdenServicioCreate(
                servicio_id=sid_uuid,
                opcion_servicio_id=opcion_uuid,
                cantidad=int(item.get("cantidad") or item.get("habitaciones") or 1),
                descripcion=item.get("descripcion"),
                precio_unitario=precio_unitario,
                total=total,
            )
        )

    if missing:
        return {
            "ok": False,
            "status": "need_more_data",
            "missing": missing,
            "message": "No pude reconocer uno o más servicios. Indica el nombre exacto del catálogo o elige una opción.",
            "options": name_suggestions,
        }

    if not detalles:
        return {
            "ok": False,
            "status": "need_more_data",
            "missing": ["orden.servicios"],
            "message": "No hay detalles válidos de servicios. Proporciona al menos uno.",
            "options": name_suggestions,
        }

    return {"ok": True, "detalles": detalles}


def _resolve_zona_id(
    db: Session, empresa_id: UUID, raw: Union[str, UUID, None], lang: str = "es"
) -> Dict[str, Any]:
    zonas = (
        db.query(ZonaGeografica)
        .filter(ZonaGeografica.empresa_id == empresa_id)
        .order_by(ZonaGeografica.nombre.asc())
        .all()
    )
    suggestions = [z.nombre for z in zonas]

    if raw is None or str(raw).strip() == "":
        if len(zonas) == 1:
            return {"ok": True, "id": zonas[0].id}
        if lang == "fr":
            message = "La zone est manquante. Indiquez le nom exact ou choisissez une option."
        elif lang == "en":
            message = "The zone is missing. Provide the exact name or choose an option."
        else:
            message = "Falta la zona. Indica el nombre exacto o elige una opción."
        return {
            "ok": False,
            "message": message,
            "options": suggestions,
        }

    if _is_uuid_like(raw):
        return {"ok": True, "id": _to_uuid(raw)}

    name = str(raw).strip()
    hit = next((z for z in zonas if z.nombre.strip().lower() == name.lower()), None)
    if not hit:
        hit = next((z for z in zonas if name.lower() in z.nombre.strip().lower()), None)
    if hit:
        return {"ok": True, "id": hit.id}

    if lang == "fr":
        message = "Je n'ai pas pu reconnaître la zone. Indiquez le nom exact ou choisissez une option."
    elif lang == "en":
        message = "I couldn't recognize the zone. Provide the exact name or choose an option."
    else:
        message = "No pude reconocer la zona. Indica el nombre exacto o elige una opción."
    return {
        "ok": False,
        "message": message,
        "options": suggestions,
    }

def _round_up_to_step(t: dtime, step_min: int) -> dtime:
    m = (t.hour * 60 + t.minute)
    rounded = ((m + step_min - 1) // step_min) * step_min
    hh, mm = divmod(rounded % (24 * 60), 60)
    return dtime(hh, mm)

def _first_available_slot(
    db: Session,
    empresa_id: UUID,
    zona_id: UUID,
    tipo_servicio_id: UUID,
    duracion_total: int,
    start_date: ddate,
    start_time: dtime,
    tz: ZoneInfo,
    step_min: int = 15,
    horizon_days: int = 14,
    work_start: dtime = dtime(8, 0),
    work_end: dtime = dtime(20, 0),
) -> Optional[tuple[ddate, dtime]]:
    # arranque: desde la hora solicitada redondeada
    cur_date = start_date
    cur_time = _round_up_to_step(start_time, step_min)

    for day in range(horizon_days):
        day_date = cur_date + timedelta(days=day)

        # el primer día, empezamos en cur_time; el resto desde work_start
        t0 = cur_time if day == 0 else work_start
        t0 = max(t0, work_start)

        # iterar minutos dentro del horario
        minutes = (work_end.hour * 60 + work_end.minute) - (t0.hour * 60 + t0.minute)
        steps = max(0, minutes // step_min)

        for i in range(steps + 1):
            cand_minutes = (t0.hour * 60 + t0.minute) + i * step_min
            hh, mm = divmod(cand_minutes, 60)
            cand_time = dtime(hh, mm)

            cand = ServicioAsignadoCreate(
                zona_id=zona_id,
                tipo_servicio_id=tipo_servicio_id,
                fecha=day_date,
                hora_inicio=cand_time,
                duracion_total=int(duracion_total),
                estado_validacion=EstadoValidacion.valido,
                estado_confirmacion="pendiente",
                # orden_id “dummy” solo para validar (si el schema lo exige)
                orden_id=uuid4(),
            )
            st = crud_servicio_asignado.validar_asignacion(
                db=db,
                empresa_id=empresa_id,
                asignacion=cand,
                trace_label="orden_upsert.slot_scan",
            )
            if st != EstadoValidacion.conflicto:
                return (day_date, cand_time)

    return None



# ===========================================================
# ============ CLASES ORIGINALES (intactas) ===============
# ===========================================================
# NOTA: aquí solo mantenemos el draft de ORDEN.

class _DraftsImpl:
    """Draft mínimo de orden (normaliza servicios y fecha/hora)."""

    def __init__(self, ctx: Dict[str, Any]):
        self.ctx = ctx

    def upsert_orden(self, **kwargs) -> Dict[str, Any]:
        # Normalización previa ligera (como tu _upsert_orden original)
        try:
            top_costo = kwargs.pop("costo", None)
            sv = kwargs.get("servicios")
            if isinstance(sv, list):
                norm_sv: List[Dict[str, Any]] = []
                for it in sv:
                    if isinstance(it, str):
                        norm_sv.append({"servicio_id": it})
                    elif isinstance(it, dict):
                        d = dict(it)
                        if "servicio_id" not in d:
                            nom = d.get("nombre") or d.get("name")
                            if isinstance(nom, str) and nom.strip():
                                d["servicio_id"] = nom.strip()
                        if "precio_unitario" not in d:
                            for alias in ("precio", "importe", "costo", "coste"):
                                if alias in d:
                                    d["precio_unitario"] = d[alias]
                                    break
                        norm_sv.append(d)
                    else:
                        norm_sv.append(it)
                if top_costo is not None and len(norm_sv) == 1 and "precio_unitario" not in norm_sv[0]:
                    norm_sv[0]["precio_unitario"] = top_costo
                kwargs = dict(kwargs)
                kwargs["servicios"] = norm_sv
        except Exception:
            pass

        try:
            args = OrdenDraft(**kwargs)
        except ValidationError as e:
            return _jsonable({
                "status": "need_more_data",
                "missing": [er["loc"][0] for er in e.errors() if er.get("loc")],
                "message": "La orden debe incluir al menos un servicio, además de fecha y hora de inicio.",
                "raw": e.errors(),
            })

        fecha_norm = _coerce_date(getattr(args, "fecha", None))
        hora_norm = _coerce_time(getattr(args, "hora_inicio", None))

        normalized = []
        for it in (args.servicios or []):
            d = {
                "servicio_id": it.servicio_id or getattr(it, "nombre", None),
                "cantidad": it.cantidad,
                "descripcion": it.descripcion,
                "precio_unitario": it.precio_unitario,
                "total": it.total,
            }
            normalized.append(d)

        payload = {
            "observaciones": args.observaciones,
            "servicios": normalized,
            "fecha": str(fecha_norm) if fecha_norm else None,
            "hora_inicio": str(hora_norm) if hora_norm else None,
        }

        # >>> CAMBIO MINIMO: si falta agenda, pedimos datos <<<
        missing: List[str] = []
        if not fecha_norm:
            missing.append("orden.fecha")
        if not hora_norm:
            missing.append("orden.hora_inicio")
        if missing:
            return _jsonable({
                "status": "need_more_data",
                "missing": missing,
                "message": (
                    "Faltan la fecha y la hora de inicio para programar la orden."
                    if len(missing) == 2
                    else ("Falta la fecha para programar la orden."
                          if "orden.fecha" in missing
                          else "Falta la hora de inicio para programar la orden.")
                ),
                "draft_orden": payload,
                "draft_servicios": normalized,
                "servicios": normalized,
                "set_flags": ["order_available"],
            })
        # <<< FIN CAMBIO >>>

        return _jsonable({
            "status": "ok",
            "draft_orden": payload,
            "draft_servicios": normalized,
            "servicios": normalized,
            "set_flags": ["order_available"],
        })


class _CreateImpl:
    """Reusa directamente tu lógica de create (con pequeños extractos en helpers arriba)."""

    def __init__(self, ctx: Dict[str, Any]):
        self.ctx = ctx
        self.log = ctx.get("logger")

   

    # ================== trozo núcleo de _create_orden ===================
    def create(self, **kw) -> Dict[str, Any]:


        impl = _CreateOrdenTools_Original(self.ctx)
        return _jsonable(impl._create_orden(**kw))
    # ======================================================================


# ============= Implementación ORIGINAL de create (tal cual) ============
#    (solo renombrada a _CreateOrdenTools_Original para usarla internamente)
class _CreateOrdenTools_Original:
    def __init__(self, ctx: Dict[str, Any]):
        self.ctx = ctx
        self.log = ctx.get("logger")

    def _create_orden(self, **kw) -> Dict[str, Any]:
        db: Session = self.ctx["db"]
        if "kwargs" in kw and isinstance(kw["kwargs"], dict):
            kw = kw["kwargs"]
        kw = _pre_normalize_incoming(kw, self.ctx)
        empresa_id: UUID = self.ctx["empresa_id"]
        user_id: Optional[UUID] = self.ctx.get("user_id")

        refs: Dict[str, Any] = self.ctx.get("refs", {}) or {}
        pending_raw = self.ctx.get("pending_info") or {}
        pending_info: Dict[str, Any] = dict(pending_raw) if isinstance(pending_raw, dict) else {}
        flags = self.ctx.get("flags") or {}
        if f.ADDR_HAS_SELECTED not in flags:
            return _jsonable({
                "status": "need_more_data",
                 "message": (
                    "Debe seleccionar primero una dirección de servicio. Para ello pide  al usuario que sseleccione una de las registradas "
                    "o que registre una nueva"
                ),
                
            })
        if f.ACCOUNT_SELECTED not in flags:
            return _jsonable({
                "status": "error",
                "message": (
                    "Debe seleccionar primero una cuenta de facturación válida. Para ello pide  al usuario que sseleccione una de las registradas "
                    "o que registre una nueva,"
                ),
                
            })
        if f.USR_HAS_DATA_CONTACT not in flags:
            return _jsonable({
                "status": "error",
                "message": (
                    "El ususario para poder contratar debe proporcionar los datos de contacto del usuario, e-mail o teléfono y deben registrarse "
                ),
                
            })
        
        if not kw.get("servicios"):
            _norm: List[Dict[str, Any]] = []
            draft_srv = (refs.get("draft_servicios") or []) or ((refs.get("draft_orden") or {}).get("servicios") or [])
            if not draft_srv:
                pi_args = (pending_info.get("args") or {})
                if isinstance(pi_args.get("servicios"), list):
                    draft_srv = pi_args["servicios"]
                elif isinstance(pi_args.get("orden"), dict):
                    o = pi_args["orden"]
                    if isinstance(o.get("servicios"), list):
                        draft_srv = o["servicios"]
                    elif "servicio" in o and o["servicio"] is not None:
                        s = o["servicio"]
                        draft_srv = s if isinstance(s, list) else [s]
            for it in (draft_srv or []):
                d = it.model_dump() if hasattr(it, "model_dump") else (dict(it) if isinstance(it, dict) else {"servicio_id": it}) 
                sid = d.get("servicio_id") or d.get("nombre") or d.get("id") or d.get("servicio")
                if not sid:
                    continue
                pu = (d.get("precio_unitario") if d.get("precio_unitario") is not None else (d.get("precio") or d.get("importe")))
                if isinstance(pu, str):
                    pu = _coerce_amount(pu)
                tot = d.get("total") if d.get("total") is not None else (d.get("costo") or d.get("importe_total"))
                if isinstance(tot, str):
                    tot = _coerce_amount(tot)
                _norm.append(
                    {
                        "servicio_id": sid,
                        "cantidad": d.get("cantidad") or d.get("habitaciones") or 1,
                        "descripcion": d.get("descripcion"),
                        "precio_unitario": pu,
                        "total": tot,
                    }
                )
            if _norm:
                kw["servicios"] = _norm

        if kw.get("servicios"):
            norm_incoming: List[Dict[str, Any]] = []
            for it in kw["servicios"]:
                d = it.model_dump() if hasattr(it, "model_dump") else dict(it)
                sid = d.get("servicio_id") or d.get("nombre") or d.get("id") or d.get("servicio")
                pu = (d.get("precio_unitario") if d.get("precio_unitario") is not None else (d.get("precio") or d.get("importe")))
                if isinstance(pu, str):
                    pu = _coerce_amount(pu)
                tot = d.get("total") or d.get("costo") or d.get("importe_total")
                if isinstance(tot, str):
                    tot = _coerce_amount(tot)
                norm_incoming.append(
                    {
                        "servicio_id": sid,
                        "cantidad": d.get("cantidad") or d.get("habitaciones") or 1,
                        "descripcion": d.get("descripcion"),
                        "precio_unitario": pu,
                        "total": tot,
                    }
                )
            kw["servicios"] = norm_incoming

        if "orden" not in kw:
            d_orden = self.ctx.get("refs", {}).get("draft_orden") or {}
            kw["orden"] = {
                "observaciones": d_orden.get("observaciones"),
                "fecha": d_orden.get("fecha"),
                "hora_inicio": d_orden.get("hora_inicio"),
                "zona": d_orden.get("zona") or d_orden.get("zona_nombre"),
            }
        else:
            kw.setdefault("orden", {})

 

        has_services = bool(kw.get("servicios"))
        is_confirmed = True 

        db = self.ctx["db"]
        empresa_id = self.ctx["empresa_id"]
        ctx_email, ctx_tel = _ctx_email_phone(self.ctx)

        c_in = (kw.get("cuenta") or {}) or {}
        if not has_services:
            rows = (
                db.query(Servicio.nombre)
                .filter(Servicio.empresa_id == empresa_id, Servicio.activo == True)
                .order_by(Servicio.nombre.asc())
                .limit(20)
                .all()
            )
            service_options = [r[0] for r in rows]
        else:
            service_options = []

        refs = self.ctx.get("refs", {}) or {}
        d_orden_any = (refs.get("draft_orden") or {})
        raw_orden = (kw.get("orden") or {})
        _fecha_in = raw_orden.get("fecha") or d_orden_any.get("fecha")
        _hora_in = (
            raw_orden.get("hora_inicio")
            or raw_orden.get("hora")
            or d_orden_any.get("hora_inicio")
            or d_orden_any.get("hora")
        )
        fecha_prog = _coerce_date(_fecha_in)
        hora_prog = _coerce_time(_hora_in)
        missing_fields = []
        if not fecha_prog:
            missing_fields.append("orden.fecha")
        if not hora_prog:
            missing_fields.append("orden.hora_inicio")
        if not has_services:
            missing_fields.append("orden.servicios")
        if missing_fields:
            return _jsonable({
                "status": "need_more_data",
                "missing": missing_fields,
                "message": "Faltan: "
                + " y ".join(
                    [
                        "la fecha y la hora de inicio"
                        if f in {"orden.fecha", "orden.hora_inicio"}
                        else "al menos un servicio (id o nombre) y su precio/cantidad"
                        for f in missing_fields
                    ]
                )
                + ".",
                "options": service_options if "orden.servicios" in missing_fields else [],
            })

            servicios_preview = [dict(s) for s in (kw.get("servicios") or [])]
            return _jsonable({
                "status": "require_confirmation",
                "message": "¿Confirmas crear la orden con los datos indicados?",
                "preview": {
                    "cuenta": c_in,
                    "direccion": kw.get("direccion") or {},
                    "orden": {
                        "fecha": str(fecha_prog),
                        "hora_inicio": str(hora_prog),
                        "metodo_pago": raw_orden.get("metodo_pago"),
                        "resumen": raw_orden.get("resumen"),
                        "observaciones": raw_orden.get("observaciones"),
                        "cotizacion": raw_orden.get("cotizacion"),
                        "zona": raw_orden.get("zona"),
                    },
                    "servicios": servicios_preview,
                },
            })

        return _CreateOrdenTools_Full(self.ctx)._create_orden_persist(**kw)


# === Persistencia completa (rama confirmada) ===
class _CreateOrdenTools_Full(_CreateOrdenTools_Original):
    def _create_orden_persist(self, **kw) -> Dict[str, Any]:
        logger.debug("[ORDEN_UPSERT] _create_orden_persist start")
        refs: Dict[str, Any] = self.ctx.get("refs", {}) or {}
        ord_in = (kw.get("orden") or {}) if isinstance(kw, dict) else {}
        fecha_prog = _coerce_date(ord_in.get("fecha"))
        hora_prog = _coerce_time(ord_in.get("hora_inicio") or ord_in.get("hora"))
        missing: List[str] = []
        if not fecha_prog:
            missing.append("orden.fecha")
        if not hora_prog:
            missing.append("orden.hora_inicio")
        if missing:
            servicios_in = kw.get("servicios") or []
            return _jsonable({
                "status": "need_more_data",
                "missing": missing,
                "message": (
                    "Faltan la fecha y la hora de inicio para programar la orden."
                    if len(missing) == 2
                    else ("Falta la fecha para programar la orden."
                          if "orden.fecha" in missing
                          else "Falta la hora de inicio para programar la orden.")
                ),
                "draft_orden": {
                    "metodo_pago": (ord_in or {}).get("metodo_pago"),
                    "resumen": (ord_in or {}).get("resumen"),
                    "cotizacion": (ord_in or {}).get("cotizacion"),
                    "observaciones": (ord_in or {}).get("observaciones"),
                    "servicios": servicios_in,
                    "fecha": str(fecha_prog) if fecha_prog else None,
                    "hora_inicio": str(hora_prog) if hora_prog else None,
                },
                "draft_servicios": servicios_in,
                "servicios": servicios_in,
                "set_flags": ["order_available"],
            })

        db: Session = self.ctx["db"]
        empresa_id: UUID = self.ctx["empresa_id"]
        user_id: Optional[UUID] = self.ctx.get("user_id")
        

        
        if not user_id:
            return {"status": "error", "message": "Falta user_id en el contexto."}

        c_in = _as_dict(kw.get("cuenta") or {})
        d_in = _as_dict(kw.get("direccion") or {})
        provided_cuenta_id = c_in.get("id")  
        provided_direccion_id = d_in.get("id") 

        mm = []
        if not provided_cuenta_id:
            mm.append("cuenta.id")
        if not provided_direccion_id:
            mm.append("direccion.id")
        if mm:
            return {"status": "need_more_data", "missing": mm, "message": "Faltan identificadores de cuenta y/o dirección."}

        cuenta = db.get(Cuenta, _to_uuid(provided_cuenta_id))
        logger.debug("[ORDEN_UPSERT] cuenta cargada cuenta_id=%s existe=%s", provided_cuenta_id, bool(cuenta))
        if not cuenta or cuenta.empresa_id != empresa_id:
            return {"status": "error", "message": "La cuenta indicada no existe o no pertenece a la empresa."}

        direccion = db.get(Direccion, _to_uuid(provided_direccion_id))
        logger.debug("[ORDEN_UPSERT] direccion cargada direccion_id=%s existe=%s", provided_direccion_id, bool(direccion))
        # Validación desactivada: pertenencia dirección->cuenta.
        # if not direccion or direccion.empresa_id != empresa_id or direccion.cuenta_id != cuenta.id:
        #     return {"status": "error", "message": "La dirección indicada no existe o no pertenece a la cuenta."}

        zona_raw = (
            ord_in.get("zona")
            or ord_in.get("zona_id")
            or ord_in.get("zona_nombre")
        )
        logger.debug("[ORDEN_UPSERT] resolviendo zona zona_raw=%s", zona_raw)
        zona_res = _resolve_zona_id(db, empresa_id, zona_raw, lang=_resolve_ctx_lang(self.ctx))
        logger.debug("[ORDEN_UPSERT] zona resuelta ok=%s zona_res=%s", zona_res.get("ok"), zona_res)
        if not zona_res.get("ok"):
            return {
                "status": "need_more_data",
                "missing": [{"field": "orden.zona", "provided": str(zona_raw), "options": zona_res.get("options", [])}],
                "message": zona_res.get("message", "Falta zona para la orden/asignación."),
                "options": zona_res.get("options", []),
            }
        zona_id_orden = zona_res["id"]

        raw_servicios = [dict(s) for s in (kw.get("servicios") or [])]
        logger.debug("[ORDEN_UPSERT] resolviendo servicios total_items=%s", len(raw_servicios))
        resolved = _resolve_servicios_to_detalles(db, empresa_id, raw_servicios)
        logger.debug(
            "[ORDEN_UPSERT] servicios resueltos ok=%s detalles=%s missing=%s",
            resolved.get("ok"),
            len(resolved.get("detalles") or []),
            resolved.get("missing"),
        )
        if not resolved.get("ok"):
            return {
                "status": resolved.get("status", "need_more_data"),
                "missing": resolved.get("missing", []),
                "message": resolved.get("message"),
                "options": resolved.get("options", []),
            }
        detalles: List[DetalleOrdenServicioCreate] = resolved["detalles"]
        if not detalles:
            return {
                "status": "need_more_data",
                "missing": ["orden.servicios"],
                "message": "Necesito al menos un servicio válido (id/nombre) y su precio/cantidad.",
            }

        tzname = self.ctx.get("timezone") or "UTC"
        try:
            tz = ZoneInfo(tzname)
        except Exception:
            tz = ZoneInfo("UTC")
            
        tipo_servicio_id = detalles[0].servicio_id
        duracion_total = int(self.ctx.get("duracion_total_default", 120))

        # 1) Validar el slot pedido
        asig_try = ServicioAsignadoCreate(
            zona_id=zona_id_orden,
            tipo_servicio_id=tipo_servicio_id,
            fecha=fecha_prog,
            hora_inicio=hora_prog,
            duracion_total=duracion_total,
            estado_validacion=EstadoValidacion.valido,
            estado_confirmacion="pendiente",
            orden_id=uuid4(),  # dummy para validar
        )

        logger.debug("[ORDEN_UPSERT] validando asignacion fecha=%s hora=%s zona_id=%s tipo_servicio_id=%s", fecha_prog, hora_prog, zona_id_orden, tipo_servicio_id)
        estado_val = crud_servicio_asignado.validar_asignacion(
            db=db,
            empresa_id=empresa_id,
            asignacion=asig_try,
            trace_label="orden_upsert.pre_create",
        )
        logger.debug("[ORDEN_UPSERT] validacion asignacion estado=%s", estado_val)

        if estado_val == EstadoValidacion.conflicto:
            # 2) Buscar primera propuesta
            step_min = int(self.ctx.get("slot_step_minutes", 15))
            horizon_days = int(self.ctx.get("slot_search_days", 14))
            proposal = _first_available_slot(
                db=db,
                empresa_id=empresa_id,
                zona_id=zona_id_orden,
                tipo_servicio_id=tipo_servicio_id,
                duracion_total=duracion_total,
                start_date=fecha_prog,
                start_time=hora_prog,
                tz=tz,
                step_min=step_min,
                horizon_days=horizon_days,
            )

            lang = _resolve_ctx_lang(self.ctx, refs)
            if proposal:
                p_date, p_time = proposal
                msg = _slot_unavailable_message(
                    lang,
                    fecha_prog,
                    hora_prog,
                    p_date,
                    p_time.strftime("%H:%M"),
                )
                propuesta_payload = {"fecha": str(p_date), "hora_inicio": p_time.strftime("%H:%M")}
            else:
                msg = _slot_unavailable_message(lang, fecha_prog, hora_prog)
                propuesta_payload = None

            return _jsonable({
                "status": "need_more_data",
                # aunque venían informadas, las ponemos en missing para forzar re-elección
                "missing": ["orden.fecha", "orden.hora_inicio"],
                "message": msg,
                "message_to_user": msg,
                "propuesta": propuesta_payload,
            })


        now = datetime.now(tz)
        fecha_orden = now.date()
        hora_inicio_orden = now.time().replace(second=0, microsecond=0)

        ord_payload = OrdenServicioCreate(
            cuenta_id=cuenta.id,
            direccion_id=direccion.id,
            fecha=fecha_orden,
            hora_inicio=hora_inicio_orden,
            zona_id=zona_id_orden,
            observaciones=ord_in.get("observaciones"),
            metodo_pago=ord_in.get("metodo_pago"),
            resumen=ord_in.get("resumen"),
            cotizacion=ord_in.get("cotizacion"),
            detalles=detalles,
        )
        try:
            logger.debug("[ORDEN_UPSERT] creando orden en DB")
            orden = crud_orden_servicio.create(
                db=db,
                obj_in=ord_payload,
                user_id=user_id,
                empresa_id=empresa_id,
            )
            db.commit()
            logger.debug("[ORDEN_UPSERT] orden creada y commit ok orden_id=%s", getattr(orden, "id", None))
            try:
                db.refresh(orden)
            except Exception:
                pass
        except Exception as e:
            db.rollback()
            error_type = type(e).__name__
            error_message = str(e)
            tb = format_exc()
            logger.info("Error al crear la orden:\n%s", tb)

            return {"status": "error", "message": "Fallo al confirmar la transacción de la orden."}
        
        # Obtener código legible de la orden (order_number), p.ej. NNN--000001
        try:
            order_number = getattr(orden, "codigo", None) or getattr(orden, "order_number", None)
        except Exception:
            order_number = None

        try:
            exists = (
                db.execute(
                    select(func.count())
                    .select_from(OrdenServicioModel)
                    .where(OrdenServicioModel.id == orden.id)
                ).scalar()
            )
            if not exists:
                return {"status": "error", "message": "La orden no se ha persistido correctamente."}
        except Exception:
            pass

        asignacion_id = None
        asignacion_echo = None
        try:
            logger.debug("[ORDEN_UPSERT] creando/validando asignacion para orden_id=%s", getattr(orden, "id", None))
            existing = crud_servicio_asignado.get_by_orden(db, orden_id=orden.id)
            if existing:
                asignacion_id = str(existing.id)
            else:
                tipo_servicio_id = detalles[0].servicio_id
                duracion_total = int(self.ctx.get("duracion_total_default", 120))
                asignacion_in = ServicioAsignadoCreate(
                    zona_id=zona_id_orden,
                    tipo_servicio_id=tipo_servicio_id,
                    fecha=fecha_prog,
                    hora_inicio=hora_prog,
                    duracion_total=int(duracion_total),
                    estado_validacion=EstadoValidacion.valido,
                    estado_confirmacion="pendiente",
                    orden_id=orden.id,
                )
                estado_val = crud_servicio_asignado.validar_asignacion(
                    db=db,
                    empresa_id=empresa_id,
                    asignacion=asignacion_in,
                    trace_label="orden_upsert.post_create",
                )
                asignacion_final = asignacion_in.model_copy(update={"estado_validacion": estado_val})
                asignacion = crud_servicio_asignado.create(db=db, obj_in=asignacion_final, empresa_id=empresa_id)
                db.commit()
                logger.debug("[ORDEN_UPSERT] asignacion creada y commit ok asignacion_id=%s", getattr(asignacion, "id", None))
                asignacion_id = str(asignacion.id)
                asignacion_echo = {
                    "id": asignacion_id,
                    "zona_id": str(zona_id_orden),
                    "tipo_servicio_id": str(tipo_servicio_id),
                    "fecha": str(fecha_prog),
                    "hora_inicio": str(hora_prog),
                    "duracion_total": int(duracion_total),
                    "estado_validacion": estado_val.value if isinstance(estado_val, EstadoValidacion) else str(estado_val),
                }
        except Exception:
            try:
                db.rollback()
            except Exception:
                pass

        echo = {
            "cuenta": {
                "id": str(getattr(cuenta, "id", "")),
                "nombre": c_in.get("nombre") or getattr(cuenta, "nombre", None),
                "apellido_1": c_in.get("apellido_1") or getattr(cuenta, "apellido_1", None),
                "apellido_2": c_in.get("apellido_2") or getattr(cuenta, "apellido_2", None),
                "email": c_in.get("email") or getattr(cuenta, "email", None),
                "user_id": str(user_id or ""),
            },
            "direccion": {
            "id": str(getattr(direccion, "id", "")),
            "calle": d_in.get("calle") or getattr(direccion, "calle", None),
            "numero_calle": d_in.get("numero_calle") or getattr(direccion, "numero_calle", None),
            "etiqueta": d_in.get("etiqueta") or getattr(direccion, "etiqueta", None),
            },
            "orden": {
            "id": str(getattr(orden, "id", "")),
            "order_number": str(order_number or ""),
            "codigo": str(order_number or ""),
            "metodo_pago": ord_in.get("metodo_pago"),
            "resumen": ord_in.get("resumen"),
            "observaciones": ord_in.get("observaciones"),
            "cotizacion": ord_in.get("cotizacion"),
            "fecha": str(getattr(orden, "fecha", fecha_orden)),
            "hora_inicio": str(getattr(orden, "hora_inicio", hora_inicio_orden)),
            "zona_id": str(zona_id_orden),
        },
            "asignacion": asignacion_echo
            or {
                "id": asignacion_id,
                "fecha": str(fecha_prog),
                "hora_inicio": str(hora_prog),
                "zona_id": str(zona_id_orden),
            },
            "servicios": [
                {
                    "servicio_id": str(d.servicio_id),
                    "cantidad": d.cantidad,
                    "precio_unitario": d.precio_unitario,
                    "total": d.total,
                }
                for d in detalles
            ],
        }

        try:
            logger.debug("[ORDEN_UPSERT] notificando operadores order_number=%s", order_number)
            notify_operadores_orden_creada(db, orden, order_number, echo=echo)
        except Exception:
            logger.exception("Error notificando operadores tras crear la orden %s con id %s", order_number, getattr(orden, "id", None))

        # Programar confirmación (mayor de ahora o planificada-24h) con canal según origen
        try:
            logger.debug("[ORDEN_UPSERT] programando confirmacion diferida order_number=%s", order_number)
            schedule_pre_confirmation_on_create(db, orden, order_number)
        except Exception:
            logger.exception("No se pudo programar el evento PRE-on-create (orden_id=%s)", getattr(orden, "id", None))

        # === enviar enlace del lector de QR a la cuenta ===
        access_send_result = None
        try:
            logger.debug("[ORDEN_UPSERT] enviando access_reader order_number=%s", order_number)
            access_impl = _SendAccessReaderImpl(self.ctx)
            access_send_result = access_impl.run(orden.id)
            logger.debug("[ORDEN_UPSERT] access_reader result=%s", access_send_result)
        except Exception:
            logger.exception(
                "Error enviando lector de acceso tras crear la orden %s (id=%s)",
                order_number,
                getattr(orden, "id", None),
            )

        # Guardamos el resultado en echo para que el agente pueda explicarlo al usuario
        if isinstance(access_send_result, dict):
            echo["access_reader"] = access_send_result

        return _jsonable({
            "status": "ok",
            "cuenta_id": str(cuenta.id),
            "contacto_id": "",
            "direccion_id": str(direccion.id),
            "orden_id": str(orden.id),
            "order_number": str(order_number or ""),
            "asignacion_id": asignacion_id,
            "echo": echo,
        })

class _SendAccessReaderImpl:
    """
    Implementación de la tool que envía a la cuenta el enlace del lector de QR
    usando el mismo canal de contratación (si es posible).
    """

    def __init__(self, ctx: Dict[str, Any]):
        self.ctx = ctx
        self.log = ctx.get("logger")

    def run(self, orden_id: UUID) -> Dict[str, Any]:
        logger.debug("[ORDEN_UPSERT] access_reader run start orden_id=%s", orden_id)
        db: Session = self.ctx["db"]
        empresa_id: UUID = self.ctx["empresa_id"]

        # 1) Cargar empresa y orden
        empresa = db.get(Empresa, empresa_id)
        if not empresa:
            return {"status": "error", "message": "Empresa no encontrada."}

        orden = db.get(OrdenServicioModel, orden_id)
        if not orden or orden.empresa_id != empresa_id:
            return {"status": "error", "message": "Orden no encontrada para esta empresa."}

        if not orden.codigo:
            return {
                "status": "error",
                "message": "La orden no tiene código, no se puede generar el QR de acceso.",
            }

        # 2) Asignación principal de la orden (la que define fecha/hora)
        asignacion = crud_servicio_asignado.get_by_orden(db, orden_id=orden.id)
        if not asignacion:
            return {
                "status": "error",
                "message": "La orden no tiene asignación de servicio programada.",
            }

        # 3) Valor del QR y URL del lector para la cuenta
        try:
            qr_value = build_access_qr_value(empresa, orden)
        except Exception as e:
            if self.log:
                self.log.exception("Error construyendo qr_value: %s", e)
            return {
                "status": "error",
                "message": "No se ha podido construir el valor del QR de acceso.",
            }

        reader_url = build_reader_url(empresa, asignacion.id, qr_value)

        # 4) Canal y contactos a partir del contexto
        email_ctx, telefono_ctx = _ctx_email_phone(self.ctx)
        channel_hint = _channel_hint_from_ctx(self.ctx)

        email = email_ctx or getattr(orden.user, "email", None)
        telefono = telefono_ctx

        if not email and not telefono:
            return {
                "status": "error",
                "message": "No tengo email ni teléfono de la cuenta para enviar el enlace.",
            }

        sent_via = None

        # Normalizamos teléfono si hay
        phone_norm = _normalize_phone(telefono) if telefono else None

        # 5) Enviar por el MISMO canal de contratación cuando sea posible
        try:
            # Caso WhatsApp
            if channel_hint == "whatsapp" and phone_norm:
                logger.debug("[ORDEN_UPSERT] access_reader sending via whatsapp to=%s", phone_norm)
                text = (
                    "Acceso a tu servicio de limpieza.\n\n"
                    "Cuando llegue el equipo, abre este enlace para leer su código QR de acceso:\n"
                    f"{reader_url}"
                )
                send_meta_message(
                    empresa=empresa,
                    canal="whatsapp",
                    to=phone_norm,
                    message=text,
                )
                sent_via = "whatsapp"

            # Caso web / otros -> email, si lo tenemos
            if sent_via is None and email:
                logger.debug("[ORDEN_UPSERT] access_reader sending via email to=%s", email)
                subject = "Enlace para acceso al servicio"
                html = (
                    "<p>Hola,</p>"
                    "<p>Cuando llegue el equipo de limpieza, abre este enlace para validar su QR de acceso:</p>"
                    f'<p><a href="{reader_url}">{reader_url}</a></p>'
                )
                send_email(email_to=email, subject=subject, html_content=html, db=db, empresa_id=empresa.id if empresa else None)
                sent_via = "email"

            # Fallback: si teníamos teléfono pero no se ha enviado aún
            if sent_via is None and phone_norm:
                logger.debug("[ORDEN_UPSERT] access_reader fallback whatsapp to=%s", phone_norm)
                text = (
                    "Acceso a tu servicio de limpieza.\n\n"
                    "Cuando llegue el equipo, abre este enlace para leer su código QR de acceso:\n"
                    f"{reader_url}"
                )
                send_meta_message(
                    empresa=empresa,
                    canal="whatsapp",
                    to=phone_norm,
                    message=text,
                )
                sent_via = "whatsapp"

        except Exception as e:
            if self.log:
                self.log.exception("Error enviando lector de acceso: %s", e)
            return {
                "status": "error",
                "message": "Error al enviar el enlace del lector de QR a la cuenta.",
            }

        if not sent_via:
            return {
                "status": "error",
                "message": "No se ha podido determinar un canal válido para enviar el enlace.",
            }

        return {
            "status": "ok",
            "channel": sent_via,
            "reader_url": reader_url,
            "qr_value": qr_value,
        }


# ===========================================================
# ============ TOOL UNIFICADA (solo draft orden + create) ===
# ===========================================================
class OrdenUpsertTool:
    """
    Tool unificada para Órdenes:
      - Modo borrador: valida/normaliza SOLO la orden (fecha/hora/servicios) y devuelve draft_orden + set_flags.
      - Modo confirmado (confirmado=True o heurística): ejecuta la creación y asignación.
    NOTA: Cuenta y Dirección se gestionan con sus tools específicas (no se generan drafts aquí).
    """

    def __init__(self, ctx: Dict[str, Any]):
        self.ctx = ctx
        self.drafts = _DraftsImpl(ctx)
        self.create = _CreateImpl(ctx)

    def _validate_create_args(
        self, kw: Dict[str, Any]
    ) -> tuple[Optional[Dict[str, Any]], Optional[CreateOrdenArgs]]:
        """
        Valida con el esquema estricto de negocio (CreateOrdenArgs) ANTES de llamar al backend.

        Devuelve:
          - (error_payload, None) si faltan datos → status=need_more_data.
          - (None, strict_args) si todo está ok y se puede persistir.
        """
        # Asegura dicts planos
        if hasattr(kw, "model_dump"):
            kw = kw.model_dump(mode="python")
        if hasattr(kw.get("orden"), "model_dump"):
            kw["orden"] = kw["orden"].model_dump(mode="python")
        if hasattr(kw.get("cotizacion"), "model_dump"):
            kw["cotizacion"] = kw["cotizacion"].model_dump(mode="python")
        if hasattr(kw.get("cuenta"), "model_dump"):
            kw["cuenta"] = kw["cuenta"].model_dump(mode="python")
        if hasattr(kw.get("direccion"), "model_dump"):
            kw["direccion"] = kw["direccion"].model_dump(mode="python")

        # Fuente de cotizacion: si no viene en args, usar selected_quotation/last_quotation del contexto
        cot_ctx = None
        refs_n=self.ctx.get("refs", {}) or {}
        sel_ctx = dict(refs_n.get("selected_ctx") or {})
        cot_ctx = sel_ctx.get("selected_quotation")
        logger.debug("COTIZACION: %s",cot_ctx, extra = {"pretty":"True"})
        logger.debug("REFS: %s",refs_n, extra = {"pretty":"True"})
        
        raw = {
            "cuenta": kw.get("cuenta") or {},
            "direccion": kw.get("direccion") or {},
            "orden": kw.get("orden") or {},
            # Toma la cotización ESTRUCTURADA del top-level si viene dict; si no, usa la del contexto.
            "cotizacion": (
                cot_ctx
            ),
            # de momento tratamos siempre este flujo como “confirmado”
            "confirmado": True,
        }

        try:
            strict = CreateOrdenArgs(**raw)
            return None, strict
        except ValidationError as e:
            missing: List[str] = []
            for err in e.errors():
                loc = err.get("loc") or ()
                if loc and loc != ("__root__",):
                    # p.ej. ('orden','fecha') -> "orden.fecha"
                    missing.append(".".join(str(p) for p in loc))
            
            missing = sorted(set(missing))
            logger.info("Error al crear la orden:\n%s", e.errors())
            return {
                "status": "need_more_data",
                "message": (
                    "Faltan datos obligatorios para crear la orden. "
                    f"Completa los campos indicados y vuelve a intentarlo. Errores: {e.errors()}"
                ),
                "missing": missing,
                "raw_errors": e.errors(),
            }, None


    def run(self, **kw) -> Dict[str, Any]:
        # Tolerar forma {"kwargs": {...}}
        if "kwargs" in kw and isinstance(kw["kwargs"], dict):
            kw = kw["kwargs"]

        # Asegura dict plano aunque venga un BaseModel
        if hasattr(kw, "model_dump"):
            kw = kw.model_dump(mode="python")
        # Normalización “sucia” para alias de LLM (fecha → orden.fecha, etc.)
        kw = _pre_normalize_incoming(kw, self.ctx)

        # Validación de negocio con CreateOrdenArgs
        error_payload, strict_args = self._validate_create_args(kw)
        if error_payload is not None:
            # Devolvemos NEED_MORE_DATA con lista de campos
            return _jsonable(error_payload)

        # A partir de aquí, SOLO usamos lo que ha pasado por CreateOrdenArgs
        payload = strict_args.model_dump(
            exclude={"refs"},
            mode="python",
        )
        # Derivar líneas de servicio a partir de la cotización (obligatoria)
        if not payload.get("servicios") and payload.get("cotizacion"):
            derived = _servicios_from_cotizacion(payload.get("cotizacion"))
            if derived:
                payload["servicios"] = derived
        # → PERSISTENCIA (reutiliza la lógica completa del create original)
        return self.create.create(**payload)


# ============ Registro como StructuredTool (LangChain) ============
def build_tools(ctx: Dict[str, Any]) -> List[Any]:
    impl = OrdenUpsertTool(ctx)

    common_metadata = {
        "allow": [[f.ACCOUNT_SELECTED,f.ADDR_HAS_SELECTED,f.USR_HAS_DATA_CONTACT,f.QUOTE_ACCEPTED,f.WITH_SERVICE_DATE]],
        "forbid": [],
        "policies": [],
        "level": 3,
        "priority": 1,
        "confirmation": "Runtime",
        "dedupe": {
            "enabled": True,
            "strategy": "orden_upsert_v1",
            # Sólo evitar repetir ejecuciones que ya hayan terminado en OK.
            # No saltamos si el registro previo fue "already_current" u otros
            # estados intermedios, para permitir reintentos con el mismo payload.
            "success_statuses": ["ok"],
            # mantener scope y statuses por defecto (user, ok|already_current)
        },
        "write": True,
        "accepts_service_name": True,
        "returns": {
            "status": "ok|require_confirmation|need_more_data|error",
            "draft_orden": "obj",
            "draft_servicios": "list",
            "set_flags": "list",
            "echo": "obj (cuando status=ok confirmado)",
            "orden_id": "UUID (cuando confirmado)",
            "order_number": "string (código legible de la orden, p.ej. NNN-000001, cuando confirmado)",
        },
        "final_flags":""

    }

    # DESCRIPCIÓN EDUCATIVA — usada por el LLM para formar los args
    edu_description = (
        "Tool de órdenes para crear o actualizar una orden de servicio. "
        "REGLAS para preparar los argumentos (LEER ANTES DE INVOCAR):\n"
        "0) Asegúrate de incluir la zona en `orden.zona`; si no la tienes explícita, "
        "puedes deducirla a partir de la dirección según tus conocimientos.\n"
        "1) Informa siempre al usuario de los precios finales de cada servicio antes de invocar la tool. "
        "Si tienes una cotización, ENVÍA `cotizacion` y NO dupliques la lista `servicios`.\n"
        "2) Agenda SIEMPRE en `orden.fecha` (YYYY-MM-DD) y `orden.hora_inicio` (HH:MM o HH:MM:SS). "
        "NUNCA pongas fecha/hora dentro de `servicios`. Si tienes un datetime ISO, "
        "SEPÁRALO en fecha + hora_inicio.\n"
        "3) Identidades: `cuenta` y `direccion` DEBEN incluir `id` (UUID). No inventes IDs; "
        "si no los tienes, pide seleccionarlos.\n"
       "5) Si falta algo, la tool responderá `status=need_more_data` con `missing`. "
        "NO afirmes éxito hasta recibir `status=ok`.\n"
        "6) Cuando la orden se crea correctamente, la tool devuelve también `order_number` con el código legible "
        "(ej. NNN--000001). Debes leerlo al usuario explícitamente."
        "7) Cuando la orden se crea, la herramienta envía AUTOMÁTICAMENTE a la cuenta el "
        "enlace al lector de QR de acceso por el mismo canal de contratación disponible "
        "(WhatsApp o email). No intentes usar ninguna otra herramienta para esto."
    )


    main_tool = StructuredTool.from_function(
        name="crear_orden_tool",
        description=edu_description,
        func=impl.run,
        args_schema=PublicCreateOrdenArgs,  # contrato visible derivado del modelo interno
        metadata={**common_metadata,  "intent_object": "crear:orden", "allowed_procedures": ["crear:orden:execute","crear:orden"]},
    )
        
    return [main_tool]
