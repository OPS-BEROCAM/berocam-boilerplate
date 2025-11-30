from __future__ import annotations
from typing import Any, Dict, List, Optional, Union
from langchain_core.tools import StructuredTool
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from uuid import UUID
from traceback import format_exc
from uuid import UUID
from datetime import datetime, date as _ddate, time as _dtime
from pydantic import BaseModel, ValidationError, model_validator, ConfigDict, Field      

from app.graph.tools_schemas.drafts import OrdenDraft
from app.graph.tools_schemas.orders import CreateOrdenArgs
from app.graph.flags import VALID_FLAGS as f

# ==== helpers mínimos que usaban los dos archivos ====
import re
from datetime import datetime, date as ddate, time as dtime
from zoneinfo import ZoneInfo

# CRUD / Schemas (create)
from sqlalchemy.exc import IntegrityError
from app.schemas.cliente import ClienteConContactoCreate
from app.schemas.direccion_cliente import DireccionClienteCreate
from app.schemas.detalle_orden_servicio import DetalleOrdenServicioCreate
from app.schemas.orden_servicio import OrdenServicioCreate
from app.schemas.contacto import ContactoCreate
from app.schemas.servicio_asignado import ServicioAsignadoCreate, EstadoValidacion
from app.crud.contacto import crud_contacto
from app.crud.cliente import crud_cliente
from app.crud.direccion_cliente import crud_direccion_cliente
from app.crud.orden_servicio import crud_orden_servicio
from app.crud.servicio_asignado import crud_servicio_asignado
from app.models.orden_servicio import OrdenServicio as OrdenServicioModel
from app.models.zona_geografica import ZonaGeografica
from app.models.servicio import Servicio
from app.models.cliente import Cliente
from app.models.direccion_cliente import DireccionCliente
from app.models.empresa import Empresa
from app.services.qr_utils import build_access_qr_value, build_reader_url
from app.services.meta_service import send_meta_message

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
# --------------------------------------


# ===== args_schema permisivo para aceptar str o dict en cliente/dirección =====
class CreateOrdenArgsLoose(BaseModel):
    """Args ‘loose’ para facilitar al LLM.
    IMPORTANTE (para el LLM):
      - Agenda SIEMPRE en `orden.fecha` (YYYY-MM-DD) y `orden.hora_inicio` (HH:MM/HH:MM:SS).
      - NO pongas fecha/hora dentro de `servicios`.
      - `cliente` y `direccion` DEBEN incluir `id` (UUID) cuando estén disponibles.
      - Debe haber ≥1 servicio con `servicio_id` y `cantidad`.
    """
    # Aceptar claves extra sin fallar (StructuredTool puede pasar extras)
    model_config = ConfigDict(extra='allow')
    
    cliente: Optional[Union[str, Dict[str, Any]]] = None
    direccion: Optional[Union[str, Dict[str, Any]]] = None
    # aceptar también str además de dict
    orden: Optional[Union[Dict[str, Any], str]] = None
    # aceptar lista de dicts/strings, un dict suelto o un string suelto
    servicios: Optional[
        Union[List[Union[Dict[str, Any], str]], Dict[str, Any], str]
    ] = None
    #confirmado: bool = Field(False,  description="Obligatorio incluirlo siempre en el payload.") 
    refs: Optional[dict[str, Any]] = Field(default=None, exclude=True)
 
                       

    @model_validator(mode="before")
    @classmethod
    def _normalize_input(cls, v: Any) -> Any:
        """Normaliza entradas muy sueltas para que pasen la validación del schema."""
        if not isinstance(v, dict):
            return v
        data = dict(v)

        # === ALIAS top-level comunes (client_id/address_id/service_id/area_m2/price/payment_condition) ===
        client_id = data.pop("client_id", None) or data.get("cliente_id")
        address_id = data.pop("address_id", None) or data.get("direccion_id")
        if client_id and not data.get("cliente"):
            data["cliente"] = {"id": str(client_id)}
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

        return data

class SendAccessReaderArgs(BaseModel):
    """
    Argumentos para enviar al cliente el enlace al lector de QR de acceso.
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

    # cliente: permitir client_id / cliente_id, uuid o nombre
    if "client_id" in data and data.get("client_id") and not data.get("cliente"):
        data["cliente"] = {"id": data["client_id"]}
        data.pop("client_id", None)
    if "cliente_id" in data and data.get("cliente_id") and not data.get("cliente"):
        data["cliente"] = {"id": data["cliente_id"]}
        data.pop("cliente_id", None)

    c = data.get("cliente")
    if isinstance(c, str) and c.strip():
        if _is_uuid_like(c):
            data["cliente"] = {"id": c.strip()}
        else:
            # Si llega un texto, lo dejamos como objeto mínimo para preview; no generamos draft
            data["cliente"] = {"nombre": c.strip()}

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

        # Alias top-level para resumen/cotizacion si llegan fuera de orden
        resumen_top = data.pop("resumen", None)
        cotizacion_top = data.pop("cotizacion", None)
        if resumen_top is not None and not data["orden"].get("resumen"):
            data["orden"]["resumen"] = resumen_top
        if cotizacion_top is not None and not data["orden"].get("cotizacion"):
            data["orden"]["cotizacion"] = cotizacion_top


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
                    norm.append(
                        {
                            "servicio_id": sid,
                            "cantidad": int(
                                it.get("cantidad") or it.get("habitaciones") or 1
                            ),
                            "descripcion": it.get("descripcion"),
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
    db: Session, empresa_id: UUID, raw: Union[str, UUID, None]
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
        return {
            "ok": False,
            "message": "Falta la zona. Indica el nombre exacto o elige una opción.",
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

    return {
        "ok": False,
        "message": "No pude reconocer la zona. Indica el nombre exacto o elige una opción.",
        "options": suggestions,
    }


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

    # Heurística original
    def _user_said_yes(self) -> bool:
        try:
            flags = set(self.ctx.get("flags") or [])
            last_decision = (self.ctx.get("last_confirm_decision") or "").strip().lower()
            if last_decision in {"yes", "y", "si", "sí"}:
                return True
            txt = (self.ctx.get("last_user_text") or "").strip().lower()
            if txt in {"si", "sí", "vale", "ok", "confirmo", "confirmar", "adelante", "de acuerdo"}:
                return True
            intent = (self.ctx.get("last_user_intent") or "").strip().lower()
            if intent in {"confirm", "accept", "yes"}:
                return True
            if "pending_confirmation" in flags and "awaiting_user_input" in flags and txt:
                return True
        except Exception:
            pass
        return False

    # ================== trozo núcleo de tu _create_orden ===================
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
        if f.CLIENT_SELECTED not in flags:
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
        is_confirmed = True # bool(kw.get("confirmado")) or (_user_said_yes_local() and has_services)

        if not is_confirmed:
            db = self.ctx["db"]
            empresa_id = self.ctx["empresa_id"]
            ctx_email, ctx_tel = _ctx_email_phone(self.ctx)

            c_in = (kw.get("cliente") or {}) or {}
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
                    "cliente": c_in,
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

        c_in = _as_dict(kw.get("cliente") or {})
        d_in = _as_dict(kw.get("direccion") or {})
        provided_cliente_id = c_in.get("id")  
        provided_direccion_id = d_in.get("id") 

        mm = []
        if not provided_cliente_id:
            mm.append("cliente.id")
        if not provided_direccion_id:
            mm.append("direccion.id")
        if mm:
            return {"status": "need_more_data", "missing": mm, "message": "Faltan identificadores de cliente y/o dirección."}

        cliente = db.get(Cliente, _to_uuid(provided_cliente_id))
        #if not cliente or cliente.empresa_id != empresa_id:
        #   return {"status": "error", "message": "El cliente indicado no existe o no pertenece a la empresa."}

        direccion = db.get(DireccionCliente, _to_uuid(provided_direccion_id))
        #f not direccion or direccion.empresa_id != empresa_id or direccion.cliente_id != cliente.id:
        #   return {"status": "error", "message": "La dirección indicada no existe o no pertenece al cliente."}

        zona_raw = (
            ord_in.get("zona")
            or ord_in.get("zona_id")
            or ord_in.get("zona_nombre")
        )
        zona_res = _resolve_zona_id(db, empresa_id, zona_raw)
        if not zona_res.get("ok"):
            return {
                "status": "need_more_data",
                "missing": [{"field": "orden.zona", "provided": str(zona_raw), "options": zona_res.get("options", [])}],
                "message": zona_res.get("message", "Falta zona para la orden/asignación."),
                "options": zona_res.get("options", []),
            }
        zona_id_orden = zona_res["id"]

        raw_servicios = [dict(s) for s in (kw.get("servicios") or [])]
        resolved = _resolve_servicios_to_detalles(db, empresa_id, raw_servicios)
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
        now = datetime.now(tz)
        fecha_orden = now.date()
        hora_inicio_orden = now.time().replace(second=0, microsecond=0)

        ord_payload = OrdenServicioCreate(
            cliente_id=cliente.id,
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
            orden = crud_orden_servicio.create(
                db=db,
                obj_in=ord_payload,
                user_id=user_id,
                empresa_id=empresa_id,
            )
            db.commit()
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
                    db=db, empresa_id=empresa_id, asignacion=asignacion_in
                )
                asignacion_final = asignacion_in.model_copy(update={"estado_validacion": estado_val})
                asignacion = crud_servicio_asignado.create(db=db, obj_in=asignacion_final, empresa_id=empresa_id)
                db.commit()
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
            "cliente": {
                "id": str(getattr(cliente, "id", "")),
                "nombre": c_in.get("nombre"),
                "apellido_1": c_in.get("apellido_1"),
                "apellido_2": c_in.get("apellido_2"),
                "email": c_in.get("email"),
                "user_id": str(user_id or ""),
            },
            "direccion": {
                "id": str(getattr(direccion, "id", "")),
                "calle": d_in.get("calle"),
                "numero_calle": d_in.get("numero_calle"),
                "etiqueta": d_in.get("etiqueta"),
            },
            "orden": {
                "id": str(getattr(orden, "id", "")),
                # código legible para que el LLM lo cante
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
            notify_operadores_orden_creada(db, orden, order_number, echo=echo)
        except Exception:
            logger.exception("Error notificando operadores tras crear la orden %s con id %s", order_number, getattr(orden, "id", None))

        # Programar confirmación (mayor de ahora o planificada-24h) con canal según origen
        try:
            schedule_pre_confirmation_on_create(db, orden, order_number)
        except Exception:
            logger.exception("No se pudo programar el evento PRE-on-create (orden_id=%s)", getattr(orden, "id", None))


        return _jsonable({
            "status": "ok",
            "cliente_id": str(cliente.id),
            "contacto_id": "",
            "direccion_id": str(direccion.id),
            "orden_id": str(orden.id),
            "order_number": str(order_number or ""),
            "asignacion_id": asignacion_id,
            "echo": echo,
        })

class _SendAccessReaderImpl:
    """
    Implementación de la tool que envía al cliente el enlace del lector de QR
    usando el mismo canal de contratación (si es posible).
    """

    def __init__(self, ctx: Dict[str, Any]):
        self.ctx = ctx
        self.log = ctx.get("logger")

    def run(self, orden_id: UUID) -> Dict[str, Any]:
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

        # 3) Valor del QR y URL del lector para el cliente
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
                "message": "No tengo email ni teléfono del cliente para enviar el enlace.",
            }

        sent_via = None

        # Normalizamos teléfono si hay
        phone_norm = _normalize_phone(telefono) if telefono else None

        # 5) Enviar por el MISMO canal de contratación cuando sea posible
        try:
            # Caso WhatsApp
            if channel_hint == "whatsapp" and phone_norm:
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
                subject = "Enlace para acceso al servicio"
                html = (
                    "<p>Hola,</p>"
                    "<p>Cuando llegue el equipo de limpieza, abre este enlace para validar su QR de acceso:</p>"
                    f'<p><a href="{reader_url}">{reader_url}</a></p>'
                )
                send_email(email_to=email, subject=subject, html_content=html)
                sent_via = "email"

            # Fallback: si teníamos teléfono pero no se ha enviado aún
            if sent_via is None and phone_norm:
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
                "message": "Error al enviar el enlace del lector de QR al cliente.",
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
    NOTA: Cliente y Dirección se gestionan con sus tools específicas (no se generan drafts aquí).
    """

    def __init__(self, ctx: Dict[str, Any]):
        self.ctx = ctx
        self.drafts = _DraftsImpl(ctx)
        self.create = _CreateImpl(ctx)

    def _user_said_yes(self) -> bool:
        return _CreateImpl(self.ctx)._user_said_yes()

    def run(self, **kw) -> Dict[str, Any]:
        # Tolerar forma {"kwargs": {...}}
        if "kwargs" in kw and isinstance(kw["kwargs"], dict):
            kw = kw["kwargs"]

        # Pre-normaliza para aceptar entradas “blandas”
        kw = _pre_normalize_incoming(kw, self.ctx)

        # ¿Confirmado?
        #confirmed = bool(kw.get("confirmado")) or self._user_said_yes()
        confirmed = True
        if confirmed:
            # → PERSISTENCIA (reutiliza la lógica completa del create original)
            return self.create.create(**kw)

        # → MODO BORRADOR: valida orden/servicios
        out: Dict[str, Any] = {"status": "ok", "set_flags": []}

        # orden/servicios (fecha/hora/servicios)
        orden_in = kw.get("orden") or {}
        servicios_in = kw.get("servicios")
        merged = dict(orden_in)
        if servicios_in is not None:
            merged["servicios"] = servicios_in
        if merged:
            r_ord = self.drafts.upsert_orden(**merged)
            if r_ord.get("status") == "need_more_data":
                return _jsonable(r_ord)
            out.update(r_ord)

        # Compacta flags
        flags = set(out.get("set_flags") or [])
        if "draft_orden" in out:
            flags.add("order_available")
        out["set_flags"] = list(flags)

        # Si ya tenemos orden con fecha/hora y ≥1 servicio ⇒ pedir confirmación
        dord = out.get("draft_orden") or (self.ctx.get("refs", {}) or {}).get("draft_orden")
        have_all = bool(
            dord
            and (dord.get("fecha") and dord.get("hora_inicio"))
            and (out.get("servicios") or out.get("draft_servicios"))
        )
        if have_all:
            resp = {
                "status": "require_confirmation",
                "message": "Tengo todo listo. ¿Confirmas crear la orden?",
                "preview": {
                    "cliente": kw.get("cliente") or {},         # opcional
                    "direccion": kw.get("direccion") or {},     # opcional
                    "orden": {
                        "fecha": str(dord.get("fecha") or ""),
                        "hora_inicio": str(dord.get("hora_inicio") or ""),
                        "metodo_pago": dord.get("metodo_pago"),
                        "resumen": dord.get("resumen"),
                        "observaciones": dord.get("observaciones"),
                        "cotizacion": dord.get("cotizacion"),
                    },
                    "servicios": out.get("servicios") or out.get("draft_servicios") or [],
                },
                "draft_orden": dord,
                "draft_servicios": out.get("draft_servicios"),
                "set_flags": out["set_flags"],
            }
            return _jsonable(resp)

        return _jsonable(out)


# ============ Registro como StructuredTool (LangChain) ============
def build_tools(ctx: Dict[str, Any]) -> List[Any]:
    impl = OrdenUpsertTool(ctx)

    common_metadata = {
        "allow": [[f.CLIENT_SELECTED,f.ADDR_HAS_SELECTED,f.USR_HAS_DATA_CONTACT]],
            
        "forbid": [],
        "policies": [],
        "level": 3,
        "priority": 1,
        "confirmation": "Runtime",
        "dedupe": True,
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
        "ENTITY=orden. Tool de órdenes para crear o actualizar una orden de servicio. "
        "REGLAS para preparar los argumentos (LEER ANTES DE INVOCAR):\n"
        "0) Asegúrate de incluir la zona; si no la tienes explícita, dedúcela de la dirección según tus conocimientos.\n"
        "1) Informa siempre al usuario de los precios finales de cada servicio antes de invocar la tool.\n"
        "2) Agenda SIEMPRE en `orden.fecha` (YYYY-MM-DD) y `orden.hora_inicio` (HH:MM o HH:MM:SS). "
        "Si tienes un datetime ISO, SEPÁRALO en fecha + hora_inicio. NO pongas fecha/hora dentro de `servicios`.\n"
        "3) Identidades: `cliente` y `direccion` DEBEN incluir `id` (UUID). No inventes IDs; si no los tienes, pide seleccionarlos.\n"
        "4) Servicios: incluye ≥1 elemento con `servicio_id` (id o nombre exacto) y `cantidad` (entero). "
        "`precio_unitario` es opcional; si tienes precio global, la tool lo distribuye cuando proceda.\n"
        "5) Si falta algo, la tool responderá `status=need_more_data` con `missing`. NO afirmes éxito hasta recibir `status=ok`.\n"
        "6) Cuando la orden se crea correctamente, la tool devuelve también `order_number` con el código legible "
        "(ej. NNN--000001). Debes leerlo al usuario explícitamente."
    )

    main_tool = StructuredTool.from_function(
        name="orden_upsert_tool",
        description=edu_description,
        func=impl.run,
        args_schema=CreateOrdenArgsLoose,  # <- relajado: acepta str/dict en cliente/dirección
        metadata={**common_metadata,  "intent_object": "crear:orden"}
    )
    
    # === NUEVA TOOL: enviar lector de acceso por el mismo canal de contratación ===
    access_impl = _SendAccessReaderImpl(ctx)
    access_tool = StructuredTool.from_function(
        name="enviar_lector_acceso_cliente",
        description=(
        "ENTITY=orden. Envía al cliente el enlace al lector de QR de acceso asociado a una orden ya creada, "
        "para que pueda validar el QR del equipo de limpieza. "
        "Úsala SOLO después de crear la orden, pasando el `orden_id` devuelto por `orden_upsert_tool`. "
        "La tool enviará el enlace por el mismo canal por el que se está realizando la contratación "
        "cuando sea posible (por ejemplo, WhatsApp si la conversación es por WhatsApp; email si es por web). "
        "No crea ni modifica la orden; solo gestiona el envío del enlace de acceso."

         ),
        func=access_impl.run,
        args_schema=SendAccessReaderArgs,
        metadata= {**common_metadata, "intent_object": "enviar_acceso:orden"}
    )
    
    return [main_tool]
