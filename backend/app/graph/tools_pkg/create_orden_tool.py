from __future__ import annotations
from typing import Any, Dict, List, Optional, Union, Tuple
from uuid import UUID
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from datetime import datetime
from sqlalchemy.exc import IntegrityError
from langchain_core.tools import StructuredTool
from zoneinfo import ZoneInfo  # timezone
from datetime import time as dtime, date as ddate
import re
from app.utils import send_email, generate_new_service_email

from app.graph.tools_schemas.orders import CreateOrdenArgs
# Política: si llega cliente.id o direccion.id, NO insertamos cliente ni dirección.

# CRUD y esquemas de negocio
from app.schemas.cliente import ClienteConContactoCreate
from app.schemas.direccion_cliente import DireccionClienteCreate
from app.schemas.detalle_orden_servicio import DetalleOrdenServicioCreate
from app.schemas.orden_servicio import OrdenServicioCreate
from app.schemas.contacto import ContactoCreate
from app.schemas.servicio_asignado import ServicioAsignadoCreate, EstadoValidacion  # EstadoConfirmacion si lo necesitas

from app.crud.contacto import crud_contacto
from app.crud.cliente import crud_cliente
from app.crud.direccion_cliente import crud_direccion_cliente
from app.crud.orden_servicio import crud_orden_servicio
from app.crud.servicio_asignado import crud_servicio_asignado

# Modelos
from app.models.servicio import Servicio
from app.models.orden_servicio import OrdenServicio as OrdenServicioModel
from app.models.zona_geografica import ZonaGeografica
from app.models.cliente import Cliente
from app.models.direccion_cliente import DireccionCliente


# ========================= Helpers generales =========================

def _normalize_phone(s: Optional[str]) -> Optional[str]:
    if not s:
        return None
    return "".join(ch for ch in str(s) if ch.isdigit())


def _normalize_str(s: Optional[str]) -> Optional[str]:
    return s.strip().lower() if isinstance(s, str) else None


def _ctx_email_phone(ctx: Dict[str, Any]) -> Tuple[Optional[str], Optional[str]]:
    """
    Obtiene email/teléfono del contexto si existen (views.user o user_ctx).
    No pisa valores explícitos del cliente, solo sirve como fallback.
    """
    email = None
    telefono = None
    views = ctx.get("views") or {}
    user_view = views.get("user") or {}
    email = user_view.get("email") or email
    telefono = user_view.get("telefono") or telefono

    # user_ctx opcional
    uctx = ctx.get("user_ctx") or {}
    email = uctx.get("email") or email
    telefono = uctx.get("telefono") or telefono

    # normalización
    email = email.strip() if isinstance(email, str) and email.strip() else None
    telefono = _normalize_phone(telefono)

    return email, telefono


def _format_cliente_option(cli: Cliente) -> Dict[str, str]:
    label = f"{(cli.nombre or '').strip()} {(cli.apellido_1 or '').strip()} · {cli.email or ''} · {cli.telefono or ''}".strip()
    return {"id": str(cli.id), "label": label}


def _candidate_clientes(
    db: Session, empresa_id: UUID, ctx: Dict[str, Any], *,
    nombre: Optional[str] = None,
    apellido_1: Optional[str] = None,
    email: Optional[str] = None,
    telefono: Optional[str] = None,
    user_id: Optional[UUID] = None,
) -> List[Dict[str, str]]:
    seen: set = set()
    out: List[Dict[str, str]] = []

    # Por user/contacto
    try:
        if user_id:
            contactos = crud_contacto.get_contactos_by_user(db, user_id=user_id) or []
            for ct in contactos:
                c = db.get(Cliente, ct.cliente_id)
                if c and c.empresa_id == empresa_id and str(c.id) not in seen:
                    seen.add(str(c.id))
                    out.append(_format_cliente_option(c))
    except Exception:
        pass

    # Por email
    if email:
        rows = db.query(Cliente).filter(
            Cliente.empresa_id == empresa_id,
            func.lower(Cliente.email) == func.lower(email)
        ).order_by(Cliente.fecha_alta.desc()).all()
        for c in rows:
            if str(c.id) not in seen:
                seen.add(str(c.id))
                out.append(_format_cliente_option(c))

    # Por teléfono
    tel = _normalize_phone(telefono)
    if tel:
        rows = db.query(Cliente).filter(
            Cliente.empresa_id == empresa_id,
            Cliente.telefono == tel
        ).order_by(Cliente.fecha_alta.desc()).all()
        for c in rows:
            if str(c.id) not in seen:
                seen.add(str(c.id))
                out.append(_format_cliente_option(c))

    # Por nombre + apellido
    if nombre:
        q = db.query(Cliente).filter(
            Cliente.empresa_id == empresa_id,
            func.lower(Cliente.nombre) == func.lower(nombre)
        )
        if apellido_1:
            q = q.filter(func.lower(Cliente.apellido_1) == func.lower(apellido_1))
        for c in q.order_by(Cliente.fecha_alta.desc()).limit(10).all():
            if str(c.id) not in seen:
                seen.add(str(c.id))
                out.append(_format_cliente_option(c))

    # Los traídos en views.address.clients_list
    try:
        views = ctx.get("views") or {}
        ids = (views.get("address") or {}).get("clients_list") or []
        for cid in ids:
            c = db.get(Cliente, UUID(str(cid)))
            if c and c.empresa_id == empresa_id and str(c.id) not in seen:
                seen.add(str(c.id))
                out.append(_format_cliente_option(c))
    except Exception:
        pass

    return out


def _candidate_direcciones(
    db: Session, empresa_id: UUID, cliente_id: UUID
) -> List[Dict[str, str]]:
    out: List[Dict[str, str]] = []
    if not cliente_id:
        return out
    dirs = db.query(DireccionCliente).filter(
        DireccionCliente.empresa_id == empresa_id,
        DireccionCliente.cliente_id == cliente_id
    ).order_by(DireccionCliente.id.desc()).all()
    for d in dirs:
        etiqueta = d.etiqueta or f"{d.calle or ''} {d.numero_calle or ''}".strip()
        out.append({"id": str(d.id), "label": etiqueta})
    return out


def _find_existing_cliente(
    db: Session, empresa_id: UUID, *,
    tipo_documento: Optional[str],
    numero_documento: Optional[str],
    email: Optional[str],
    telefono: Optional[str],
    nombre: Optional[str],
    apellido_1: Optional[str],
    log=None
) -> Optional[Cliente]:
    # 1) por documento (único)
    doc = (numero_documento or "").strip() if numero_documento else None
    if doc:
        cli = db.query(Cliente).filter(
            Cliente.numero_documento == doc,
            Cliente.empresa_id == empresa_id
        ).first()
        if cli:
            if log:
                log.info("create_orden_tool: cliente detectado por documento=%s", doc)
            return cli

    # 2) por email exacto (case-insensitive)
    if email:
        rows = (
            db.query(Cliente)
            .filter(
                func.lower(Cliente.email) == func.lower(email),
                Cliente.empresa_id == empresa_id,
            )
            .order_by(Cliente.fecha_alta.desc())
        ).all()
        if len(rows) == 1:
            if log:
                log.info("create_orden_tool: cliente detectado por email=%s", email)
            return rows[0]
        if len(rows) > 1 and nombre:
            nn, na = _normalize_str(nombre), _normalize_str(apellido_1)
            for r in rows:
                if _normalize_str(r.nombre) == nn and (
                    _normalize_str(r.apellido_1) == na if na else True
                ):
                    if log:
                        log.info(
                            "create_orden_tool: cliente detectado por email+nombre=%s/%s",
                            email,
                            nombre,
                        )
                    return r

    # 3) por teléfono normalizado
    tel = _normalize_phone(telefono)
    if tel:
        rows = (
            db.query(Cliente)
            .filter(Cliente.telefono == tel, Cliente.empresa_id == empresa_id)
            .order_by(Cliente.fecha_alta.desc())
        ).all()
        if len(rows) == 1:
            if log:
                log.info("create_orden_tool: cliente detectado por telefono=%s", tel)
            return rows[0]
        if len(rows) > 1 and nombre:
            nn, na = _normalize_str(nombre), _normalize_str(apellido_1)
            for r in rows:
                if _normalize_str(r.nombre) == nn and (
                    _normalize_str(r.apellido_1) == na if na else True
                ):
                    if log:
                        log.info(
                            "create_orden_tool: cliente detectado por telefono+nombre=%s/%s",
                            tel,
                            nombre,
                        )
                    return r

    return None


def _find_existing_direccion(
    db: Session,
    cliente_id: UUID,
    empresa_id: UUID,
    *,
    etiqueta: Optional[str],
    calle: Optional[str],
    numero_calle: Optional[int],
    poblacion: Optional[str],
    provincia: Optional[str],
    codigo_postal: Optional[str],
) -> Optional[DireccionCliente]:
    q = db.query(DireccionCliente).filter(
        DireccionCliente.cliente_id == cliente_id, DireccionCliente.empresa_id == empresa_id
    )
    if calle:
        q = q.filter(func.lower(DireccionCliente.calle) == func.lower(calle))
    if numero_calle is not None:
        q = q.filter(DireccionCliente.numero_calle == numero_calle)
    if poblacion:
        q = q.filter(func.lower(DireccionCliente.poblacion) == func.lower(poblacion))
    if provincia:
        q = q.filter(func.lower(DireccionCliente.provincia) == func.lower(provincia))
    if codigo_postal:
        q = q.filter(func.lower(DireccionCliente.codigo_postal) == func.lower(codigo_postal))
    rows = q.order_by(DireccionCliente.id.desc()).all()
    if not rows:
        return None
    if etiqueta:
        for r in rows:
            if _normalize_str(r.etiqueta) == _normalize_str(etiqueta):
                return r
    return rows[0]


def _is_uuid_like(v: Union[str, UUID]) -> bool:
    if isinstance(v, UUID):
        return True
    try:
        UUID(str(v))
        return True
    except Exception:
        return False


def _to_uuid(v: Union[str, UUID]) -> Optional[UUID]:
    if isinstance(v, UUID):
        return v
    try:
        return UUID(str(v))
    except Exception:
        return None


# ========================= Normalización de entradas flexibles =========================

def _best_match_address_id_from_views(ctx: Dict[str, Any], raw: str) -> Optional[str]:
    """Intenta mapear un texto tipo 'Calle Adelfas 12' al id en views.address.address_list."""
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
            # Puntuación simple: longitud del overlapping
            if query in text:
                score = len(query)
            elif text in query:
                score = len(text)
            else:
                # coincidencia parcial por palabras
                common = sum(1 for w in query.split() if w and w in text)
                score = common
            if score > best_score:
                best_score = score
                best_id = it.get("id")
        return best_id
    except Exception:
        return None


def _parse_street_and_number(raw: str) -> Tuple[Optional[str], Optional[int]]:
    """
    Extrae (calle, numero) de strings como:
    - 'Calle Adelfas 12'
    - 'Adelfas, 12'
    - 'C/ Lirios, 48'
    """
    if not isinstance(raw, str):
        return None, None
    s = raw.strip()
    # 1) Callee + coma + número  -> "Adelfas, 12"
    m = re.match(r"^\s*([^\d,]+?)[, ]+\s*(\d{1,5})\s*$", s)
    if m:
        street = m.group(1).strip()
        num = int(m.group(2))
        return street, num
    # 2) ... número al final -> "Calle Adelfas 12"
    m = re.match(r"^\s*([^\d]+?)\s+(\d{1,5})\s*$", s)
    if m:
        street = m.group(1).strip().strip(",")
        num = int(m.group(2))
        return street, num
    return None, None


def _pre_normalize_incoming(kw: Dict[str, Any], ctx: Dict[str, Any]) -> Dict[str, Any]:
    """
    Acepta formas "blandas" desde el LLLM y las convierte a lo que espera CreateOrdenArgs:
      - cliente: str -> {"nombre": ...}
      - direccion: str -> {"id": <match>} o parse "calle"/"numero_calle"
      - servicios: str | [str] -> [{"servicio_id": name, "cantidad": 1}]
      - mapeo de campos sueltos top-level -> orden.{fecha,hora_inicio,zona}
      - direccion_id top-level -> direccion.id
    """
    data = dict(kw or {})

    # direccion_id top-level
    if "direccion_id" in data and data.get("direccion_id"):
        data["direccion"] = {"id": data["direccion_id"]}
        data.pop("direccion_id", None)

    # cliente
    c = data.get("cliente")
    if isinstance(c, str) and c.strip():
        data["cliente"] = {"nombre": c.strip()}

    # direccion
    d = data.get("direccion")
    if isinstance(d, str) and d.strip():
        raw = d.strip()
        # 1) intenta resolver contra views.address
        match_id = _best_match_address_id_from_views(ctx, raw)
        if match_id:
            data["direccion"] = {"id": match_id}
        else:
            # 2) intenta parsear calle/numero
            calle, numero = _parse_street_and_number(raw)
            payload: Dict[str, Any] = {}
            if calle:
                payload["calle"] = calle
            if numero is not None:
                payload["numero_calle"] = numero
            if payload:
                data["direccion"] = payload
            else:
                # última opción: etiqueta
                data["direccion"] = {"etiqueta": raw}

    # servicios (top-level)
    srv = data.get("servicios")
    if isinstance(srv, str) and srv.strip():
        data["servicios"] = [{"servicio_id": srv.strip(), "cantidad": 1}]
    elif isinstance(srv, list):
        norm = []
        for it in srv:
            if isinstance(it, str):
                norm.append({"servicio_id": it.strip(), "cantidad": 1})
            elif isinstance(it, dict):
                # mínimo cambio: respetar dicts entrantes
                norm.append(it)
        if norm:
            data["servicios"] = norm

    # orden (acepta strings como observaciones; mapea top-level fecha/hora/zona)
    o = data.get("orden")
    if isinstance(o, str) and o.strip():
        data["orden"] = {"observaciones": o.strip()}
    if "fecha" in data or "hora_inicio" in data or "zona" in data or "zona_id" in data or "zona_nombre" in data:
        data.setdefault("orden", {})
        if data.get("fecha"):
            data["orden"]["fecha"] = data["fecha"]
            data.pop("fecha", None)
        if data.get("hora_inicio"):
            data["orden"]["hora_inicio"] = data["hora_inicio"]
            data.pop("hora_inicio", None)
        # soporta zona por nombre, id o nombre explícito
        if data.get("zona_id") or data.get("zona"):
            data["orden"]["zona"] = data.get("zona_id") or data.get("zona")
            data.pop("zona_id", None)
            data.pop("zona", None)
        if data.get("zona_nombre"):
            data["orden"]["zona"] = data["zona_nombre"]
            data.pop("zona_nombre", None)

    # Alias: aceptar "hora" como "hora_inicio" (top-level y dentro de orden)
    if data.get("hora") and not data.get("hora_inicio"):
        data.setdefault("orden", {})
        data["orden"]["hora_inicio"] = data.pop("hora")

    if isinstance(data.get("orden"), dict):
        o = data["orden"]
        if o.get("hora") and not o.get("hora_inicio"):
            o["hora_inicio"] = o.pop("hora")


    # >>> CAMBIO MÍNIMO: elevar servicios desde orden.servicio / orden.servicios si no hay top-level <<<
    if isinstance(data.get("orden"), dict) and not data.get("servicios"):
        o = data["orden"]
        if "servicios" in o and o["servicios"] is not None:
            data["servicios"] = o["servicios"]
        elif "servicio" in o and o["servicio"] is not None:
            svc = o["servicio"]
            if isinstance(svc, list):
                data["servicios"] = svc
            elif isinstance(svc, dict):
                data["servicios"] = [svc]
            else:
                data["servicios"] = [{"servicio_id": str(svc), "cantidad": 1}]
            o.pop("servicio", None)
    # <<< FIN CAMBIO MÍNIMO >>>

    return data


# ========================= Servicios y zona =========================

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

    detalles: List[DetalleOrdenServicioCreate] = []
    missing: List[Dict[str, Any]] = []

    for i, item in enumerate(raw_servicios):
        raw_sid = item.get("servicio_id") or item.get("id")  # <- mínimo cambio: aceptar 'id'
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
                        func.lower(Servicio.nombre) == func.lower(func.trim(name)),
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

        detalles.append(
            DetalleOrdenServicioCreate(
                servicio_id=sid_uuid,
                cantidad=int(item.get("cantidad") or item.get("habitaciones") or 1),
                descripcion=item.get("descripcion"),
                precio_unitario=item.get("precio_unitario") if item.get("precio_unitario") is not None else item.get("precio"),
                total=item.get("total"),
            )
        )

    if missing:
        return {
            "ok": False,
            "status": "need_more_data",
            "missing": missing,
            "message": (
                "No pude reconocer uno o más servicios. "
                "Indica el nombre exacto del catálogo o elige una de las opciones."
            ),
            "options": name_suggestions,
        }

    return {"ok": True, "detalles": detalles}


def _resolve_zona_id(
    db: Session, empresa_id: UUID, raw: Union[str, UUID, None]
) -> Dict[str, Any]:
    """
    Devuelve:
      OK: {"ok": True, "id": UUID}
      FALTA INFO: {"ok": False, "message": "...", "options": [nombres]}
    Reglas extra:
      - Si no viene nombre y la empresa tiene una sola zona, usarla.
    """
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


def _as_dict(x):
    try:
        # Pydantic v2
        if hasattr(x, "model_dump"):
            return x.model_dump(mode="json")
        # Pydantic v1
        if hasattr(x, "dict"):
            return x.dict()
    except Exception:
        pass
    return x if isinstance(x, dict) else {}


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


# ----------------- Cálculo automático de duración -----------------

def _safe_int(v) -> Optional[int]:
    try:
        return int(v)
    except Exception:
        return None


def _lookup_servicio_duracion_min(db: Session, empresa_id: UUID, servicio_id: UUID) -> Optional[int]:
    serv = db.query(Servicio).filter(
        Servicio.empresa_id == empresa_id, Servicio.id == servicio_id
    ).first()
    if not serv:
        return None

    for attr in (
        "duracion_minutos",
        "duracion",
        "tiempo_estimado_min",
        "tiempo_estimado",
        "duracion_estimada_min",
        "duracion_estimada",
    ):
        if hasattr(serv, attr):
            val = getattr(serv, attr)
            n = _safe_int(val)
            if n and n > 0:
                return n

    base = None
    per_unit = None
    for attr in ("duracion_base_min", "duracion_base_minutos", "duracion_base"):
        if hasattr(serv, attr):
            base = _safe_int(getattr(serv, attr)) or base
    for attr in ("minutos_por_unidad", "duracion_por_unidad_min", "minutos_por_habitacion"):
        if hasattr(serv, attr):
            per_unit = _safe_int(getattr(serv, attr)) or per_unit

    if (base is not None) or (per_unit is not None):
        return (base or 0) + (per_unit or 0)

    return None


def _parse_unidades_desde_desc(texto: Optional[str]) -> Optional[int]:
    if not texto:
        return None
    m = re.search(r"(\d+)\s*(hab(itaci(o|ó)n(es)?)?|cuartos?|ba(ñ|n)os?|rooms?)", texto, re.I)
    if m:
        return _safe_int(m.group(1))
    m = re.search(r"\b(\d+)\b", texto)
    if m:
        return _safe_int(m.group(1))
    return None


def _compute_duracion_total(
    db: Session, empresa_id: UUID, detalles: List[DetalleOrdenServicioCreate], *, default_min: int = 120
) -> int:
    total = 0
    for d in detalles:
        per_service_min = _lookup_servicio_duracion_min(db, empresa_id, d.servicio_id)
        if not per_service_min:
            base_min = 90
            extra_por_unidad = 30
            unidades = d.cantidad or _parse_unidades_desde_desc(d.descripcion) or 1
            per_service_min = base_min + max(0, unidades - 1) * extra_por_unidad
        unidades_desc = _parse_unidades_desde_desc(d.descripcion)
        if d.cantidad and d.cantidad > 1 and not unidades_desc:
            per_service_min = per_service_min * d.cantidad
        total += per_service_min
    return int(total) if total > 0 else default_min

# ========================= Herramienta principal =========================


class CreateOrdenTools:
    def __init__(self, ctx: Dict[str, Any]):
        self.ctx = ctx
        self.log = ctx.get("logger")

    # ---------------- Heurística local de “confirmación” ----------------
    def _user_said_yes(self) -> bool:
        """
        Intenta detectar confirmación desde el contexto, para no quedar colgados
        si el gating no inyecta confirmado=True.
        """
        try:
            # flags típicos que deja el grafo
            flags = set(self.ctx.get("flags") or [])
            last_decision = (self.ctx.get("last_confirm_decision") or "").strip().lower()
            if last_decision in {"yes", "y", "si", "sí"}:
                return True

            # textos sueltos
            txt = (self.ctx.get("last_user_text") or "").strip().lower()
            if txt in {"si", "sí", "vale", "ok", "confirmo", "confirmar", "adelante", "de acuerdo"}:
                return True

            # intención NLU
            intent = (self.ctx.get("last_user_intent") or "").strip().lower()
            if intent in {"confirm", "accept", "yes"}:
                return True

            # Si venimos de pending_confirmation y el usuario contestó algo (no vacío), asume “sí”
            if "pending_confirmation" in flags and "awaiting_user_input" in flags and txt:
                return True
        except Exception:
            pass
        return False
    # --------------------------------------------------------------------

    def _resolve_servicio_id(
        self, db: Session, empresa_id, value: Union[str, UUID]
    ) -> Tuple[Optional[UUID], List[str]]:
        if isinstance(value, UUID):
            return value, []
        if isinstance(value, str):
            s = value.strip()
            try:
                return UUID(s), []
            except Exception:
                pass
            row = db.execute(
                select(Servicio.id).where(
                    Servicio.empresa_id == empresa_id,
                    Servicio.activo == True,
                    func.lower(Servicio.nombre) == func.lower(s),
                )
            ).first()
            if row:
                return row[0], []
            rows = db.execute(
                select(Servicio.nombre, Servicio.id).where(
                    Servicio.empresa_id == empresa_id,
                    Servicio.activo == True,
                    Servicio.nombre.ilike(f"%{s}%"),
                ).limit(5)
            ).all()
            if len(rows) == 1:
                return rows[0][1], []
            return None, [r[0] for r in rows]
        return None, []

    def _create_orden(self, **kw) -> Dict[str, Any]:
        db: Session = self.ctx["db"]

        # tolera la forma {"kwargs": {...}}
        if "kwargs" in kw and isinstance(kw["kwargs"], dict):
            kw = kw["kwargs"]

        # NORMALIZACIÓN PREVIA (acepta formas blandas desde el LLM)
        kw = _pre_normalize_incoming(kw, self.ctx)

        empresa_id: UUID = self.ctx["empresa_id"]
        user_id: Optional[UUID] = self.ctx.get("user_id")

        # ------ Hidratación desde drafts si faltan partes ------
        refs: Dict[str, Any] = self.ctx.get("refs", {}) or {}
        if not kw.get("cliente") and refs.get("draft_cliente"):
            kw["cliente"] = refs["draft_cliente"]
        if not kw.get("direccion") and refs.get("draft_direccion"):
            kw["direccion"] = refs["draft_direccion"]

        # --- servicios desde drafts si no vinieron ---
        if not kw.get("servicios"):
            _norm = []
            if refs.get("draft_servicios"):
                _draft_srv = refs["draft_servicios"] or []
            else:
                _draft_srv = ((refs.get("draft_orden") or {}).get("servicios")) or []
            for it in _draft_srv:
                d = it.model_dump() if hasattr(it, "model_dump") else dict(it)
                sid = d.get("servicio_id") or d.get("nombre") or d.get("id")  # <- mínimo cambio: aceptar 'id'
                if not sid:
                    continue
                _norm.append(
                    {
                        "servicio_id": sid,
                        "cantidad": d.get("cantidad") or d.get("habitaciones") or 1,
                        "descripcion": d.get("descripcion"),
                        "precio_unitario": (d.get("precio_unitario") if d.get("precio_unitario") is not None else d.get("precio")),
                        "total": d.get("total"),
                    }
                )
            if _norm:
                kw["servicios"] = _norm

             # >>>>> CAMBIO MÍNIMO: recuperar servicios desde pending_info si siguen faltando <<<<<
        if not kw.get("servicios"):
            pi = refs.get("pending_info") or {}
            p_args = (pi.get("args") or {})
            srv_candidates = []
            # 1) top-level servicios
            if isinstance(p_args.get("servicios"), list) and p_args["servicios"]:
                srv_candidates = p_args["servicios"]
            # 2) orden.servicios / orden.servicio (singular)
            elif isinstance(p_args.get("orden"), dict):
                o = p_args["orden"]
                if isinstance(o.get("servicios"), list) and o["servicios"]:
                    srv_candidates = o["servicios"]
                elif "servicio" in o and o["servicio"] is not None:
                    s = o["servicio"]
                    srv_candidates = s if isinstance(s, list) else [s]

            if srv_candidates:
                norm = []
                for it in srv_candidates:
                    dd = it.model_dump() if hasattr(it, "model_dump") else dict(it) if isinstance(it, dict) else {"servicio_id": it}
                    sid = dd.get("servicio_id") or dd.get("id") or dd.get("nombre")
                    if not sid:
                        continue
                    norm.append({
                        "servicio_id": sid,
                        "cantidad": dd.get("cantidad") or dd.get("habitaciones") or 1,
                        "descripcion": dd.get("descripcion"),
                        "precio_unitario": (dd.get("precio_unitario") if dd.get("precio_unitario") is not None else dd.get("precio")),
                        "total": dd.get("total") if dd.get("total") is not None else dd.get("costo"),
                    })
                if norm:
                    kw["servicios"] = norm
        # <<<<< FIN CAMBIO MÍNIMO >>>>>


        # --- NORMALIZACIÓN de servicios ---
        if kw.get("servicios"):
            norm_incoming: List[Dict[str, Any]] = []
            for it in kw["servicios"]:
                d = it.model_dump() if hasattr(it, "model_dump") else dict(it)
                sid = d.get("servicio_id") or d.get("nombre") or d.get("id")  # <- mínimo cambio: aceptar 'id'
                norm_incoming.append(
                    {
                        "servicio_id": sid,
                        "cantidad": d.get("cantidad") or d.get("habitaciones") or 1,
                        "descripcion": d.get("descripcion"),
                        "precio_unitario": (d.get("precio_unitario") if d.get("precio_unitario") is not None else d.get("precio")),
                        "total": d.get("total"),
                    }
                )
            kw["servicios"] = norm_incoming

        if "orden" not in kw:
            d_orden = refs.get("draft_orden") or {}
            kw["orden"] = {
                "observaciones": d_orden.get("observaciones"),
                "fecha": d_orden.get("fecha"),
                "hora_inicio": d_orden.get("hora_inicio"),
                "zona": d_orden.get("zona") or d_orden.get("zona_nombre"),
            }

        # >>>> VALIDACIÓN Pydantic tras normalizar <<<<
        args = CreateOrdenArgs(**kw)

        if self.log:
            self.log.info(
                "create_orden_tool: START confirmado=%s policy=%s flags=%s",
                getattr(args, "confirmado", None),
                self.ctx.get("policy"),
                self.ctx.get("flags"),
            )

        # === Autoconfirmación defensiva para evitar bloqueo ===
        is_confirmed = bool(getattr(args, "confirmado", False)) or self._user_said_yes()

        # ===========================================================
        # FASE PREVIA (no confirmada): asegurar cliente + dirección
        # ===========================================================
        if not is_confirmed:
            # --- Resolver/Ofrecer CLIENTE ---
            ctx_email, ctx_tel = _ctx_email_phone(self.ctx)
            c = args.cliente
            provided_cliente_id = getattr(getattr(args, "cliente", None), "id", None)
            cliente: Optional[Cliente] = None

            if provided_cliente_id:
                cliente = db.get(Cliente, provided_cliente_id)
                if not cliente or cliente.empresa_id != empresa_id:
                    return {"status": "error", "message": "Cliente indicado no existe o no pertenece a la empresa."}
            else:
                # Buscar candidatos y ofrecer
                clientes_opts = _candidate_clientes(
                    db,
                    empresa_id,
                    self.ctx,
                    nombre=getattr(c, "nombre", None),
                    apellido_1=getattr(c, "apellido_1", None),
                    email=(c.email or ctx_email),
                    telefono=(c.telefono or ctx_tel),
                    user_id=self.ctx.get("user_id"),
                )
                if len(clientes_opts) == 1:
                    # Autoselección (un único candidato claro)
                    cliente = db.get(Cliente, UUID(clientes_opts[0]["id"]))
                elif len(clientes_opts) > 1:
                    return {
                        "status": "need_more_data",
                        "ask_spec": [
                            {
                                "field": "cliente.id",
                                "label": "Selecciona el cliente",
                                "ask": "¿Qué cliente quieres usar?",
                                "format": "uuid",
                                "options": clientes_opts,
                            }
                        ],
                        "message": "He encontrado varios clientes que podrían encajar. Elige uno.",
                    }
                else:
                    # Pedir mínimos para crear
                    missing_min = []
                    if not getattr(c, "nombre", None):
                        missing_min.append("cliente.nombre")
                    if not (c.email or ctx_email):
                        missing_min.append("cliente.email")
                    if missing_min:
                        return {
                            "status": "need_more_data",
                            "missing": missing_min,
                            "message": "Faltan datos mínimos del cliente (nombre y email) o elige un cliente existente.",
                        }

            # Determinar cliente_id para buscar direcciones
            cliente_id_for_address = str(
                getattr(cliente, "id", "") or getattr(getattr(args, "cliente", None), "id", "")
            ).strip()
            if cliente and not cliente_id_for_address:
                cliente_id_for_address = str(cliente.id)

            # --- Resolver/Ofrecer DIRECCIÓN (requiere cliente) ---
            provided_direccion_id = getattr(getattr(args, "direccion", None), "id", None)
            direccion: Optional[DireccionCliente] = None

            if provided_direccion_id:
                direccion = db.get(DireccionCliente, provided_direccion_id)
                if (
                    not direccion
                    or direccion.empresa_id != empresa_id
                    or (cliente and direccion.cliente_id != cliente.id)
                ):
                    return {
                        "status": "error",
                        "message": "La dirección indicada no existe o no pertenece al cliente.",
                    }
            else:
                if cliente_id_for_address and _is_uuid_like(cliente_id_for_address):
                    dir_opts = _candidate_direcciones(db, empresa_id, UUID(cliente_id_for_address))
                    if len(dir_opts) == 1:
                        direccion = db.get(DireccionCliente, UUID(dir_opts[0]["id"]))
                    elif len(dir_opts) > 1:
                        return {
                            "status": "need_more_data",
                            "ask_spec": [
                                {
                                    "field": "direccion.id",
                                    "label": "Selecciona la dirección",
                                    "ask": "¿Qué dirección quieres usar?",
                                    "format": "uuid",
                                    "options": dir_opts,
                                }
                            ],
                            "message": "Este cliente tiene varias direcciones. Elige una.",
                        }
                    else:
                        # Pedir mínimos para crear dirección
                        d = args.direccion
                        missing_dir = []
                        if not getattr(d, "calle", None):
                            missing_dir.append("direccion.calle")
                        if getattr(d, "numero_calle", None) in (None, ""):
                            missing_dir.append("direccion.numero_calle")
                        if not getattr(d, "poblacion", None):
                            missing_dir.append("direccion.poblacion")
                        if not getattr(d, "provincia", None):
                            missing_dir.append("direccion.provincia")
                        if missing_dir:
                            return {
                                "status": "need_more_data",
                                "missing": missing_dir,
                                "message": "Faltan datos mínimos de la dirección o elige una existente.",
                            }

            # --- Fecha/hora programadas obligatorias ---
            d_orden_any = self.ctx.get("refs", {}).get("draft_orden") or {}
            d_orden = _as_dict(d_orden_any)
            raw_orden_any = kw.get("orden") or {}
            raw_orden = _as_dict(raw_orden_any)
            _fecha_in = getattr(args.orden, "fecha", None) or raw_orden.get("fecha") or d_orden.get("fecha")
            _hora_in = getattr(args.orden, "hora_inicio", None) or raw_orden.get("hora_inicio") or raw_orden.get("hora") or d_orden.get("hora_inicio") or d_orden.get("hora")
            fecha_prog = _coerce_date(_fecha_in)
            hora_prog = _coerce_time(_hora_in)
            if not (fecha_prog and hora_prog):
                return {
                    "status": "need_more_data",
                    "missing": (["orden.fecha"] if not fecha_prog else [])
                    + (["orden.hora_inicio"] if not hora_prog else []),
                    "message": "Necesito la fecha y la hora de inicio programadas para poder confirmar.",
                }

            # Con cliente + dirección + fecha/hora listas → pedir confirmación
            cliente_preview = args.cliente.model_dump()
            if cliente and not cliente_preview.get("id"):
                cliente_preview["id"] = str(cliente.id)
            if not cliente_preview.get("user_id") and user_id:
                cliente_preview["user_id"] = str(user_id)

            servicios_preview = [s.model_dump() for s in args.servicios]
            for sp in servicios_preview:
                sp.setdefault("_nota", "Se resolverá a catálogo al confirmar")

            return {
                "status": "require_confirmation",
                "message": "¿Confirmas crear la orden con el cliente y la dirección indicados?",
                "preview": {
                    "cliente": cliente_preview,
                    "direccion": args.direccion.model_dump(mode="json"),
                    "orden": args.orden.model_dump(mode="json"),
                    "servicios": servicios_preview,
                },
            }

        # ===========================================================
        # PERSISTENCIA (confirmado=True): requiere cliente+dirección
        # ===========================================================
        if self.log:
            self.log.info("create_orden_tool: PERSIST branch → resolviendo servicios")

        # Servicios
        raw = [s.model_dump() for s in args.servicios]
        resolved = _resolve_servicios_to_detalles(db, empresa_id, raw)
        if not resolved.get("ok"):
            if self.log:
                self.log.warning("create_orden_tool: servicios sin resolver -> %s", resolved)
            return {
                "status": resolved.get("status", "need_more_data"),
                "missing": resolved.get("missing", []),
                "message": resolved.get("message"),
                "options": resolved.get("options", []),
            }
        detalles: List[DetalleOrdenServicioCreate] = resolved["detalles"]

        # Cliente (obligatorio)
        c = args.cliente
        provided_cliente_id = getattr(getattr(args, "cliente", None), "id", None)
        ctx_email, ctx_tel = _ctx_email_phone(self.ctx)
        effective_email = c.email or ctx_email
        effective_tel = c.telefono or ctx_tel

        cliente: Optional[Cliente] = None
        if provided_cliente_id:
            cliente = db.get(Cliente, provided_cliente_id)
            if not cliente or cliente.empresa_id != empresa_id:
                return {"status": "error", "message": "Cliente indicado no existe o no pertenece a la empresa."}
        else:
            cliente = _find_existing_cliente(
                db,
                empresa_id,
                tipo_documento=getattr(c, "tipo_documento", None),
                numero_documento=getattr(c, "numero_documento", None),
                email=effective_email,
                telefono=effective_tel,
                nombre=getattr(c, "nombre", None),
                apellido_1=getattr(c, "apellido_1", None),
                log=self.log,
            )

        if not cliente:
            # Crear con mínimos
            missing_min = []
            if not getattr(c, "nombre", None):
                missing_min.append("cliente.nombre")
            if not effective_email:
                missing_min.append("cliente.email")
            if missing_min:
                return {
                    "status": "need_more_data",
                    "missing": missing_min,
                    "message": "Faltan datos mínimos del cliente (nombre y email) para crear.",
                }
            cli_payload = {
                "nombre": c.nombre,
                "apellido_1": c.apellido_1,
                "apellido_2": c.apellido_2,
                "email": effective_email,
                "telefono": effective_tel,
                "tipo_documento": getattr(c, "tipo_documento", None),
                "numero_documento": getattr(c, "numero_documento", None),
                "nacionalidad": getattr(c, "nacionalidad", None),
                "tipo_cliente": getattr(c, "tipo_cliente", None) or getattr(c, "tipo", None) or "persona",
                "sexo": getattr(c, "sexo", None),
                "fecha_nacimiento": getattr(c, "fecha_nacimiento", None),
            }
            try:
                cliente = crud_cliente.create(db, cliente_in=ClienteConContactoCreate(**cli_payload), empresa_id=empresa_id)
            except IntegrityError:
                db.rollback()
                # Reintentar reutilizar
                cliente = _find_existing_cliente(
                    db,
                    empresa_id,
                    tipo_documento=getattr(c, "tipo_documento", None),
                    numero_documento=getattr(c, "numero_documento", None),
                    email=effective_email,
                    telefono=effective_tel,
                    nombre=getattr(c, "nombre", None),
                    apellido_1=getattr(c, "apellido_1", None),
                    log=self.log,
                )
                if not cliente:
                    return {"status": "error", "message": "No pude crear ni reutilizar el cliente."}

        # Vincular contacto ↔ user
        try:
            if self.ctx.get("user_id"):
                existentes = crud_contacto.get_contactos_by_user(db, user_id=self.ctx["user_id"]) or []
                if not any(str(ctt.cliente_id) == str(cliente.id) for ctt in existentes):
                    contacto_in = ContactoCreate(
                        cliente_id=cliente.id,
                        user_id=self.ctx["user_id"],
                        rol="principal",
                        principal=True,
                        email=effective_email or getattr(c, "email", None),
                        telefono=effective_tel or getattr(c, "telefono", None),
                    )
                    crud_contacto.create_contacto(db, contacto_in=contacto_in)
        except Exception:
            try:
                db.rollback()
            except Exception:
                pass

        # Dirección (obligatoria)
        provided_direccion_id = getattr(getattr(args, "direccion", None), "id", None)
        direccion: Optional[DireccionCliente] = None
        if provided_direccion_id:
            direccion = db.get(DireccionCliente, provided_direccion_id)
            if not direccion or direccion.empresa_id != empresa_id or direccion.cliente_id != cliente.id:
                return {
                    "status": "error",
                    "message": "La dirección indicada no existe o no pertenece al cliente.",
                }
        else:
            etiqueta_dir = (getattr(args.direccion, "etiqueta", None) or "") or f"{args.direccion.calle}, {args.direccion.numero_calle}"
            direccion = _find_existing_direccion(
                db,
                cliente_id=cliente.id,
                empresa_id=empresa_id,
                etiqueta=etiqueta_dir,
                calle=getattr(args.direccion, "calle", None),
                numero_calle=getattr(args.direccion, "numero_calle", None),
                poblacion=getattr(args.direccion, "poblacion", None),
                provincia=getattr(args.direccion, "provincia", None),
                codigo_postal=getattr(args.direccion, "codigo_postal", None),
            )
            if not direccion:
                # Crear con mínimos
                d = args.direccion
                missing_dir = []
                if not getattr(d, "calle", None):
                    missing_dir.append("direccion.calle")
                if getattr(d, "numero_calle", None) in (None, ""):
                    missing_dir.append("direccion.numero_calle")
                if not getattr(d, "poblacion", None):
                    missing_dir.append("direccion.poblacion")
                if not getattr(d, "provincia", None):
                    missing_dir.append("direccion.provincia")
                if missing_dir:
                    return {
                        "status": "need_more_data",
                        "missing": missing_dir,
                        "message": "Faltan datos mínimos de la dirección para crear.",
                    }
                dir_in = DireccionClienteCreate(
                    cliente_id=cliente.id,
                    etiqueta=etiqueta_dir,
                    calle=d.calle,
                    numero_calle=d.numero_calle,
                    referencia=d.referencia,
                    sector=d.sector,
                    poblacion=d.poblacion,
                    provincia=d.provincia,
                    codigo_postal=d.codigo_postal,
                    empresa_id=empresa_id,
                )
                try:
                    direccion = crud_direccion_cliente.create(db, obj_in=dir_in, empresa_id=empresa_id)
                except IntegrityError:
                    db.rollback()
                    return {"status": "error", "message": "No pude crear la dirección (restricción/duplicado)."}

        # Fecha/hora de ALTA (now)
        tzname = self.ctx.get("timezone") or "UTC"
        try:
            tz = ZoneInfo(tzname)
        except Exception:
            tz = ZoneInfo("UTC")
        now = datetime.now(tz)
        fecha_orden = now.date()
        hora_inicio_orden = now.time().replace(second=0, microsecond=0)

        # Fecha/hora PROGRAMADA (obligatoria)
        d_orden_any = self.ctx.get("refs", {}).get("draft_orden") or {}
        d_orden = _as_dict(d_orden_any)
        raw_orden_any = kw.get("orden") or {}
        raw_orden = _as_dict(raw_orden_any)
        _fecha_in = getattr(args.orden, "fecha", None) or raw_orden.get("fecha") or d_orden.get("fecha")
        _hora_in = getattr(args.orden, "hora_inicio", None) or raw_orden.get("hora_inicio") or raw_orden.get("hora") or d_orden.get("hora_inicio") or d_orden.get("hora")
        fecha_prog = _coerce_date(_fecha_in)
        hora_prog = _coerce_time(_hora_in)
        if not (fecha_prog and hora_prog):
            return {
                "status": "need_more_data",
                "missing": (["orden.fecha"] if not fecha_prog else []) + (["orden.hora_inicio"] if not hora_prog else []),
                "message": "Necesito la fecha y hora de inicio programadas.",
            }

        # Zona
        zona_raw = (
            getattr(args.orden, "zona_id", None)
            or getattr(args.orden, "zona", None)
            or getattr(args.orden, "zona_nombre", None)
            or getattr(args.direccion, "sector", None)
            or getattr(args.direccion, "poblacion", None)
            or getattr(args.direccion, "provincia", None)
            or self.ctx.get("zona_id")
            or self.ctx.get("zona_nombre")
        )
        zona_res = _resolve_zona_id(db, empresa_id, zona_raw)
        if not zona_res.get("ok"):
            first = (
                db.query(ZonaGeografica.id)
                .filter(ZonaGeografica.empresa_id == empresa_id)
                .order_by(ZonaGeografica.nombre.asc())
                .first()
            )
            if first:
                zona_id_orden = first[0]
            else:
                return {
                    "status": "need_more_data",
                    "missing": [{"field": "orden.zona", "provided": str(zona_raw), "options": zona_res.get("options", [])}],
                    "message": zona_res.get("message", "Falta zona para la orden/asignación."),
                    "options": zona_res.get("options", []),
                }
        else:
            zona_id_orden = zona_res["id"]

        # Orden + detalles
        ord_in = OrdenServicioCreate(
            cliente_id=cliente.id,
            direccion_id=direccion.id,
            fecha=fecha_orden,
            hora_inicio=hora_inicio_orden,
            zona_id=zona_id_orden,
            observaciones=args.orden.observaciones,
            detalles=detalles,
        )
        orden = crud_orden_servicio.create(
            db=db,
            obj_in=ord_in,
            user_id=user_id or cliente.id,
            empresa_id=empresa_id,
        )

        # Confirmar a BBDD
        try:
            db.commit()
        except Exception:
            db.rollback()
            return {"status": "error", "message": "Fallo al confirmar la transacción de la orden."}
        try:
            db.refresh(orden)
        except Exception:
            pass

        # Post-commit sanity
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

        # ServicioAsignado
        asignacion_id = None
        asignacion_echo = None
        try:
            existing = crud_servicio_asignado.get_by_orden(db, orden_id=orden.id)
            if existing:
                asignacion_id = str(existing.id)
            else:
                if detalles:
                    tipo_servicio_id = detalles[0].servicio_id
                    duracion_total = _compute_duracion_total(
                        db, empresa_id, detalles, default_min=int(self.ctx.get("duracion_total_default", 120))
                    )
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
                "nombre": getattr(c, "nombre", None),
                "apellido_1": getattr(c, "apellido_1", None),
                "apellido_2": getattr(c, "apellido_2", None),
                "email": effective_email or getattr(c, "email", None),
                "user_id": str(getattr(c, "user_id", None) or user_id or ""),
            },
            "direccion": {
                "id": str(getattr(direccion, "id", "")),
                "calle": args.direccion.calle,
                "numero_calle": args.direccion.numero_calle,
                "etiqueta": args.direccion.etiqueta,
            },
            "orden": {
                "id": str(getattr(orden, "id", "")),
                "observaciones": args.orden.observaciones,
                # usa variables locales si el modelo no expone estos campos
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

        # Email de alta (best-effort)
        try:
            email_to = "jesusvelasquezg@icloud.com"
            texto_servicio = (
                f"Orden {echo['orden']['id']} registrada para {echo['cliente']['nombre']} "
                f"{echo['cliente']['apellido_1']} {echo['cliente']['apellido_2'] or ''}. "
                f"Programado: {echo['asignacion'].get('fecha','')} "
                f"{echo['asignacion'].get('hora_inicio','')}. "
                f"Dirección: {echo['direccion'].get('etiqueta') or (echo['direccion']['calle'] + ' ' + str(echo['direccion']['numero_calle']))}."
            ).strip()
            email_data = generate_new_service_email(email_to=email_to, texto_servicio=texto_servicio)
            send_email(email_to=email_to, subject="Registro de solicitud de Servicio", html_content=email_data.html_content)
        except Exception:
            pass

        return {
            "status": "ok",
            "cliente_id": str(cliente.id),
            "contacto_id": "",
            "direccion_id": str(direccion.id),
            "orden_id": str(orden.id),
            "asignacion_id": asignacion_id,
            "echo": echo,
        }

    def as_tools(self) -> List[Any]:
        return [
            StructuredTool.from_function(
                name="create_orden_tool",
                description=(
                    "Crea una orden completa (cliente → dirección → orden con servicios). "
                    "Además crea la asignación programada (servicio_asignado) con la fecha/hora del usuario. "
                    "Para persistir se requiere cliente, dirección y confirmado=True. "
                    "En fase previa ofrece clientes/direcciones existentes para elegir. "
                    "Usa SIEMPRE esta herramienta para una **nueva reserva** (NO uses update_orden_tool si no hay orden_id)."
                ),
                func=self._create_orden,
                args_schema=CreateOrdenArgs,
                metadata={
                    #"allow": [["address_available", "order_available"]],
                    "allow": [["ADDR_HAS_SELECTED"], ["ADDR_HAS_ANY"], []],
                    "write": True,
                    "dedupe": True,
                    #"policies": [["todo_reunido_y_confirmado"]],
                    "needs_confirmation": True,
                    "accepts_service_name": True,
                    "example_confirm_revise": {
                        "decision": "revise",
                        "tool": "create_orden_tool",
                        "args": {
                            "cliente": {"nombre": "<nombre>", "email": "<email>"},
                            "direccion": {"id": "<direccion_id|opcional>", "calle": "<calle>", "numero_calle": 12, "poblacion": "<ciudad>", "provincia": "<provincia>"},
                            "orden": {"fecha": "2025-10-08", "hora_inicio": "09:00", "zona": "<zona|opcional>"},
                            "servicios": [{"servicio_id": "Limpieza General Básica", "cantidad": 1}],
                            "confirmado": False
                        }
                    },
                    "returns": {
                        "status": "ok|require_confirmation|need_more_data|error",
                        "cliente_id": "UUID",
                        "contacto_id": "UUID",
                        "direccion_id": "UUID",
                        "orden_id": "UUID",
                        "asignacion_id": "UUID",
                    },
                },
            )
        ]


def build_tools(ctx: Dict[str, Any]) -> List[Any]:
    return CreateOrdenTools(ctx).as_tools()
