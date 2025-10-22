from __future__ import annotations
from typing import Any, Dict, List, Optional, Union
from langchain_core.tools import StructuredTool

from sqlalchemy.orm import Session
from uuid import UUID

# Drafts (solo orden)
from pydantic import BaseModel, ValidationError
from app.models.servicio import Servicio
from app.graph.tools_schemas.drafts import OrdenDraft

# Create (mantenemos el import por compatibilidad, pero usaremos un args_schema "loose")
from app.graph.tools_schemas.orders import CreateOrdenArgs
from sqlalchemy import select, func

# ==== helpers mínimos que usaban los dos archivos ====
import re
from datetime import datetime, date as ddate, time as dtime
from zoneinfo import ZoneInfo

# CRUD / Schemas (create)
from sqlalchemy.exc import IntegrityError
from app.utils import send_email, generate_new_service_email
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
from app.models.cliente import Cliente
from app.models.direccion_cliente import DireccionCliente

from app.graph.flags import VALID_FLAGS as f


# ===== args_schema permisivo para aceptar str o dict en cliente/dirección =====
class CreateOrdenArgsLoose(BaseModel):
    cliente: Optional[Union[str, Dict[str, Any]]] = None
    direccion: Optional[Union[str, Dict[str, Any]]] = None
    orden: Optional[Dict[str, Any]] = None
    servicios: Optional[List[Dict[str, Any]]] = None
    confirmado: bool = False


def _coerce_date(v):
    if isinstance(v, ddate):
        return v
    if isinstance(v, str) and v.strip():
        s = v.strip()
        for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
            try:
                return datetime.strptime(s, fmt).date()
            except Exception:
                pass
    return None


def _coerce_time(v):
    if isinstance(v, dtime):
        return v
    if isinstance(v, str) and v.strip():
        s = v.strip()
        for fmt in ("%H:%M", "%H:%M:%S"):
            try:
                return datetime.strptime(s, fmt).time().replace(microsecond=0)
            except Exception:
                pass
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

    # Permitimos pasar direccion_id o direccion como string, pero sin generar draft
    if "direccion_id" in data and data.get("direccion_id"):
        data["direccion"] = {"id": data["direccion_id"]}
        data.pop("direccion_id", None)

    # cliente: permitir uuid o nombre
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
        if precio_global and isinstance(data.get("servicios"), list) and data["servicios"]:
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
            return {
                "status": "need_more_data",
                "missing": [er["loc"][0] for er in e.errors() if er.get("loc")],
                "message": "La orden debe incluir al menos un servicio, además de fecha y hora de inicio.",
                "raw": e.errors(),
            }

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
            "fecha": fecha_norm,
            "hora_inicio": hora_norm,
        }
        return {
            "status": "ok",
            "draft_orden": payload,
            "draft_servicios": normalized,
            "servicios": normalized,
            "set_flags": ["order_available"],
        }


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
        # Para mantener intacta tu semántica, importamos aquí tu clase entera:
        # En vez de duplicar 100% todo el código, encapsulamos tu flujo original.
        impl = _CreateOrdenTools_Original(self.ctx)
        return impl._create_orden(**kw)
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
        pending_info: Dict[str, Any] = refs.get("pending_info") or {}

        # Ya no absorbemos draft_direccion desde refs: lo gestiona su tool propia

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

        # Heurística confirmación (idéntica a la clase original)
        def _user_said_yes_local() -> bool:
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

        has_services = bool(kw.get("servicios"))
        is_confirmed = bool(kw.get("confirmado")) or (_user_said_yes_local() and has_services)

        # === si no confirmado, devolvemos la misma fase previa de la tool original ===
        if not is_confirmed:
            db = self.ctx["db"]
            empresa_id = self.ctx["empresa_id"]
            ctx_email, ctx_tel = _ctx_email_phone(self.ctx)

            c_in = (kw.get("cliente") or {}) or {}  # solo para preview si llega algo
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

            # fecha/hora faltantes?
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
                return {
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
                }

            # si pasa mínimos → require_confirmation con preview
            servicios_preview = [dict(s) for s in (kw.get("servicios") or [])]
            return {
                "status": "require_confirmation",
                "message": "¿Confirmas crear la orden con los datos indicados?",
                "preview": {
                    "cliente": c_in,                      # opcional; lo maneja la tool de cliente
                    "direccion": kw.get("direccion") or {},  # opcional; lo maneja la tool de dirección
                    "orden": raw_orden,
                    "servicios": servicios_preview,
                },
            }

        # === confirmado ⇒ ejecuta íntegramente tu rama de persistencia original ===
        return _CreateOrdenTools_Full(self.ctx)._create_orden_persist(**kw)


# === Copia de tu create “persistencia completa” (rama confirmada) ===
class _CreateOrdenTools_Full(_CreateOrdenTools_Original):
    def _create_orden_persist(self, **kw) -> Dict[str, Any]:
        kw = dict(kw or {})
        kw.setdefault("confirmado", True)
        return super()._create_orden(**kw)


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
        confirmed = bool(kw.get("confirmado")) or self._user_said_yes()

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
                return r_ord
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
            return {
                "status": "require_confirmation",
                "message": "Tengo todo listo. ¿Confirmas crear la orden?",
                "preview": {
                    "cliente": kw.get("cliente") or {},         # opcional
                    "direccion": kw.get("direccion") or {},     # opcional
                    "orden": {
                        "fecha": str(dord.get("fecha") or ""),
                        "hora_inicio": str(dord.get("hora_inicio") or ""),
                        "observaciones": dord.get("observaciones"),
                    },
                    "servicios": out.get("servicios") or out.get("draft_servicios") or [],
                },
                # devolvemos solo los elementos de orden
                "draft_orden": dord,
                "draft_servicios": out.get("draft_servicios"),
                "set_flags": out["set_flags"],
            }

        return out


# ============ Registro como StructuredTool (LangChain) ============
def build_tools(ctx: Dict[str, Any]) -> List[Any]:
    impl = OrdenUpsertTool(ctx)

    common_metadata = {
        # OR lógico: permitir borradores con dirección seleccionada o cliente seleccionado
        "allow": [
            ["ADDR_HAS_SELECTED", "client_selected", f.USR_HAS_DATA_CONTACT],
        ],
        "forbid": [],
        "policies": [],
        "level": 3,
        "priority": 1,
        "confirmation": True,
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
        },
    }

    main_tool = StructuredTool.from_function(
        name="orden_upsert_tool",
        description=(
            "Tool de órdenes: en modo previo valida y devuelve draft_orden (fecha/hora/servicios) "
            "con set_flags; si 'confirmado=True' (o el usuario confirma), crea la orden y la asignación. "
            "Cliente y Dirección se gestionan con sus tools propias."
        ),
        func=impl.run,
        args_schema=CreateOrdenArgsLoose,  # <- relajado: acepta str/dict en cliente/dirección
        metadata=common_metadata,
    )

    # Aliases de compatibilidad para prompts/modelos legacy
    alias_1 = StructuredTool.from_function(
        name="tool_create_order",
        description="Alias legacy de orden_upsert_tool",
        func=impl.run,
        args_schema=CreateOrdenArgsLoose,  # <- relajado
        metadata=common_metadata,
    )
    alias_2 = StructuredTool.from_function(
        name="functions.tool_create_order",
        description="Alias legacy (compatibilidad) de orden_upsert_tool",
        func=impl.run,
        args_schema=CreateOrdenArgsLoose,  # <- relajado
        metadata=common_metadata,
    )

    return [main_tool, alias_1, alias_2]
