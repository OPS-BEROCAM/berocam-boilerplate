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

from app.models.cliente import Cliente
from app.models.direccion_cliente import DireccionCliente

def _normalize_phone(s: Optional[str]) -> Optional[str]:
    if not s: return None
    return "".join(ch for ch in str(s) if ch.isdigit())

def _normalize_str(s: Optional[str]) -> Optional[str]:
    return s.strip().lower() if isinstance(s, str) else None

def _find_existing_cliente(db: Session, empresa_id: UUID, *, tipo_documento: Optional[str], numero_documento: Optional[str], email: Optional[str], telefono: Optional[str], nombre: Optional[str], apellido_1: Optional[str]) -> Optional[Cliente]:
    # 1) por documento (único)
    doc = (numero_documento or "").strip() if numero_documento else None
    if doc:
        cli = db.query(Cliente).filter(Cliente.numero_documento == doc, Cliente.empresa_id == empresa_id).first()
        if cli: return cli
    # 2) por email exacto
    if email:
        rows = (db.query(Cliente)
                  .filter(func.lower(Cliente.email) == func.lower(email), Cliente.empresa_id == empresa_id)
                  .order_by(Cliente.fecha_alta.desc())
                ).all()
        if len(rows) == 1: return rows[0]
        if len(rows) > 1 and nombre:
            nn, na = _normalize_str(nombre), _normalize_str(apellido_1)
            for r in rows:
                if _normalize_str(r.nombre) == nn and (_normalize_str(r.apellido_1) == na if na else True):
                    return r
    # 3) por teléfono normalizado
    tel = _normalize_phone(telefono)
    if tel:
        rows = (db.query(Cliente)
                  .filter(Cliente.telefono == tel, Cliente.empresa_id == empresa_id)
                  .order_by(Cliente.fecha_alta.desc())
                ).all()
        if len(rows) == 1: return rows[0]
        if len(rows) > 1 and nombre:
            nn, na = _normalize_str(nombre), _normalize_str(apellido_1)
            for r in rows:
                if _normalize_str(r.nombre) == nn and (_normalize_str(r.apellido_1) == na if na else True):
                    return r
    return None

def _find_existing_direccion(db: Session, cliente_id: UUID, empresa_id: UUID, *, etiqueta: Optional[str], calle: Optional[str], numero_calle: Optional[int], poblacion: Optional[str], provincia: Optional[str], codigo_postal: Optional[str]) -> Optional[DireccionCliente]:
    q = db.query(DireccionCliente).filter(
        DireccionCliente.cliente_id == cliente_id,
        DireccionCliente.empresa_id == empresa_id
    )
    if calle:        q = q.filter(func.lower(DireccionCliente.calle) == func.lower(calle))
    if numero_calle is not None: q = q.filter(DireccionCliente.numero_calle == numero_calle)
    if poblacion:    q = q.filter(func.lower(DireccionCliente.poblacion) == func.lower(poblacion))
    if provincia:    q = q.filter(func.lower(DireccionCliente.provincia) == func.lower(provincia))
    if codigo_postal:q = q.filter(func.lower(DireccionCliente.codigo_postal) == func.lower(codigo_postal))
    rows = q.order_by(DireccionCliente.id.desc()).all()
    if not rows: return None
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


def _resolve_servicios_to_detalles(
    db: Session,
    empresa_id: UUID,
    raw_servicios: List[Dict[str, Any]],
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
        raw_sid = item.get("servicio_id")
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

        # DEBUG opcional
        # if getattr(self, "log", None):
        #     self.log.info("servicio raw=%r -> sid=%s", raw_sid, str(sid_uuid) if sid_uuid else "NO-RESUELTO")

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
                cantidad=int(item.get("cantidad") or 1),
                descripcion=item.get("descripcion"),
                precio_unitario=item.get("precio_unitario"),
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
    db: Session,
    empresa_id: UUID,
    raw: Union[str, UUID, None],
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
    hit = next(
        (z for z in zonas if z.nombre.strip().lower() == name.lower()), None
    )
    if not hit:
        hit = next(
            (z for z in zonas if name.lower() in z.nombre.strip().lower()), None
        )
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


# ----------------- NUEVO: cálculo automático de duración -----------------

def _safe_int(v) -> Optional[int]:
    try:
        return int(v)
    except Exception:
        return None

def _lookup_servicio_duracion_min(db: Session, empresa_id: UUID, servicio_id: UUID) -> Optional[int]:
    """
    Intenta leer del catálogo algún campo de duración común.
    Si no existe ninguno, devuelve None (no rompe).
    """
    serv = db.query(Servicio).filter(
        Servicio.empresa_id == empresa_id,
        Servicio.id == servicio_id
    ).first()
    if not serv:
        return None

    # Atributos comunes que puede tener el modelo Servicio
    for attr in (
        "duracion_minutos", "duracion", "tiempo_estimado_min",
        "tiempo_estimado", "duracion_estimada_min", "duracion_estimada"
    ):
        if hasattr(serv, attr):
            val = getattr(serv, attr)
            n = _safe_int(val)
            if n and n > 0:
                return n

    # Alternativa: base + por unidad si existiera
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
    """
    Heurística: extrae número de habitaciones/baños/etc. de la descripción.
    """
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
    db: Session,
    empresa_id: UUID,
    detalles: List[DetalleOrdenServicioCreate],
    *,
    default_min: int = 120
) -> int:
    """
    Suma las duraciones estimadas por cada detalle. Si el catálogo no informa,
    aplica heurística simple: 90 min base + 30 por unidad extra.
    """
    total = 0
    for d in detalles:
        per_service_min = _lookup_servicio_duracion_min(db, empresa_id, d.servicio_id)

        if not per_service_min:
            base_min = 90
            extra_por_unidad = 30
            unidades = d.cantidad or _parse_unidades_desde_desc(d.descripcion) or 1
            per_service_min = base_min + max(0, unidades - 1) * extra_por_unidad

        # Si cantidad > 1 y la descripción no indica unidades, multiplicar
        unidades_desc = _parse_unidades_desde_desc(d.descripcion)
        if d.cantidad and d.cantidad > 1 and not unidades_desc:
            per_service_min = per_service_min * d.cantidad

        total += per_service_min

    return int(total) if total > 0 else default_min
# -------------------------------------------------------------------------


class CreateOrdenTools:
    def __init__(self, ctx: Dict[str, Any]):
        self.ctx = ctx
        self.log = ctx.get("logger")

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
        empresa_id: UUID = self.ctx["empresa_id"]
        user_id: Optional[UUID] = self.ctx.get("user_id")

        # ------ Hidratación desde drafts si faltan partes ------
        refs: Dict[str, Any] = self.ctx.get("refs", {}) or {}
        if not kw.get("cliente") and refs.get("draft_cliente"):
            kw["cliente"] = refs["draft_cliente"]
        if not kw.get("direccion") and refs.get("draft_direccion"):
            kw["direccion"] = refs["draft_direccion"]
        # --- servicios desde drafts ---
        if not kw.get("servicios"):
            _norm = []
            # 1) si alguien guardó draft_servicios aparte
            if refs.get("draft_servicios"):
                _draft_srv = refs["draft_servicios"] or []
            else:
                # 2) si solo existen en draft_orden.servicios
                _draft_srv = ((refs.get("draft_orden") or {}).get("servicios")) or []

            for it in _draft_srv:
                d = it.model_dump() if hasattr(it, "model_dump") else dict(it)
                sid = d.get("servicio_id") or d.get("nombre")   # <- acepta nombre
                if not sid:
                    continue
                _norm.append({
                    "servicio_id": sid,                          # nombre o UUID; se resuelve después
                    "cantidad": d.get("cantidad") or 1,
                    "descripcion": d.get("descripcion"),
                    "precio_unitario": (
                        d.get("precio_unitario")
                        if d.get("precio_unitario") is not None
                        else d.get("precio")
                    ),
                    "total": d.get("total"),
                })
            if _norm:
                kw["servicios"] = _norm

        if "orden" not in kw:
            # respetar observaciones y FECHA/HORA de draft_orden si están
            d_orden = refs.get("draft_orden") or {}
            kw["orden"] = {
                "observaciones": d_orden.get("observaciones"),
                "fecha": d_orden.get("fecha"),
                "hora_inicio": d_orden.get("hora_inicio"),
                "zona": d_orden.get("zona") or d_orden.get("zona_nombre"),
            }

        args = CreateOrdenArgs(**kw)

        # Preferencias para deducir zona si no viene en orden
        zona_name_raw = (
            getattr(args.orden, "zona", None)
            or getattr(args.orden, "zona_nombre", None)
            or getattr(args.direccion, "sector", None)
            or getattr(args.direccion, "poblacion", None)
            or getattr(args.direccion, "provincia", None)
            or self.ctx.get("zona_nombre")
        )

        if self.log:
            self.log.info(
                "create_orden_tool: START confirmado=%s policy=%s flags=%s",
                getattr(args, "confirmado", None),
                self.ctx.get("policy"),
                self.ctx.get("flags"),
            )

        # ------ Confirmación previa ------
        if not args.confirmado:
            cliente_preview = args.cliente.model_dump()
            if not cliente_preview.get("user_id") and user_id:
                cliente_preview["user_id"] = str(user_id)
            servicios_preview = [s.model_dump() for s in args.servicios]
            for sp in servicios_preview:
                sp.setdefault("_nota", "Se resolverá a catálogo al confirmar")
            if self.log:
                self.log.info("create_orden_tool: PREVIEW -> pidiendo confirmación")
            return {
                "status": "require_confirmation",
                "message": "¿Confirmas crear el cliente, la dirección y la orden con estos datos?",
                "preview": {
                    "cliente": cliente_preview,
                    "direccion": args.direccion.model_dump(mode="json"),
                    "orden": args.orden.model_dump(mode="json"),
                    "servicios": servicios_preview,
                },
            }

        # ------ Resolver servicios a UUID y construir detalles ------
        if self.log:
            self.log.info("create_orden_tool: PERSIST branch → resolviendo servicios")
        raw = [s.model_dump() for s in args.servicios]
        resolved = _resolve_servicios_to_detalles(db, empresa_id, raw)
        if not resolved.get("ok"):
            if self.log:
                self.log.warning(
                    "create_orden_tool: servicios sin resolver -> %s", resolved
                )
            return {
                "status": resolved.get("status", "need_more_data"),
                "missing": resolved.get("missing", []),
                "message": resolved.get("message"),
                "options": resolved.get("options", []),
            }
        detalles: List[DetalleOrdenServicioCreate] = resolved["detalles"]

        # ------ Validación suave cliente ------
        c = args.cliente
        # --- Regla de IDs explícitos ---
        provided_cliente_id = getattr(getattr(args, "cliente", None), "id", None)
        provided_direccion_id = getattr(getattr(args, "direccion", None), "id", None)

        # Si viene cliente.id, lo cargamos y prohibimos crear cliente/dirección nuevos
        forbid_inserts = False
        cliente = None
        if provided_cliente_id:
            cliente = db.get(Cliente, provided_cliente_id)
            if not cliente or getattr(cliente, "empresa_id", None) != empresa_id:
                return {"status": "error", "message": "Cliente indicado no existe o no pertenece a la empresa."}
            forbid_inserts = True

        tipo_cliente = getattr(c, "tipo_cliente", None) or getattr(c, "tipo", None)

        required_missing: List[str] = []
        if not getattr(c, "nombre", None):
            required_missing.append("cliente.nombre")
        if not getattr(c, "email", None):
            required_missing.append("cliente.email")
        if required_missing:
            return {
                "status": "need_more_data",
                "missing": required_missing,
                "message": "Faltan datos mínimos del cliente (nombre y email).",
            }

        tipo_cliente = (
            getattr(c, "tipo_cliente", None) or getattr(c, "tipo", None) or "persona"
        )

        fecha_nac = getattr(c, "fecha_nacimiento", None)
        if isinstance(fecha_nac, str) and fecha_nac.strip():
            try:
                fecha_nac = datetime.strptime(
                    fecha_nac, "%d/%m/%Y" if "/" in fecha_nac else "%Y-%m-%d"
                ).date()
            except Exception:
                fecha_nac = None

        required_missing = []
        if not getattr(c, "tipo_documento", None):
            required_missing.append("tipo_documento")
        if not getattr(c, "numero_documento", None):
            required_missing.append("numero_documento")
        if not getattr(c, "nacionalidad", None):
            required_missing.append("nacionalidad")
        if not tipo_cliente:
            required_missing.append("tipo_cliente")
        if not getattr(c, "sexo", None):
            required_missing.append("sexo")
        if not (fecha_nac or getattr(c, "fecha_nacimiento", None)):
            required_missing.append("fecha_nacimiento")

        if required_missing:
            return {
                "status": "need_more_data",
                "missing": required_missing,
                "message": (
                    "Faltan datos obligatorios del cliente para crear la orden. "
                    "Estos campos se usan para cumplir la restricción única en BBDD."
                ),
            }

        # ------ Cliente (reutiliza por documento; fallback tras IntegrityError) ------
        cli_payload = {
            "nombre": c.nombre,
            "apellido_1": c.apellido_1,
            "apellido_2": c.apellido_2,
            "email": c.email,
            "telefono": c.telefono,
            "tipo_documento": c.tipo_documento,
            "numero_documento": c.numero_documento,
            "nacionalidad": c.nacionalidad,
            "tipo_cliente": tipo_cliente,
            "sexo": c.sexo,
            "fecha_nacimiento": fecha_nac or c.fecha_nacimiento,
        }

        cliente = None
        # 1) intentar reutilizar
        doc = None
        try:
            v = getattr(c, "numero_documento", None)
            doc = v.strip() if isinstance(v, str) else v
        except Exception:
            doc = getattr(c, "numero_documento", None)

        if doc:
            cliente = crud_cliente.get_by_doc(db, doc, empresa_id)

        if not cliente:
            cliente = _find_existing_cliente(
                db, empresa_id,
                tipo_documento=getattr(c, "tipo_documento", None),
                numero_documento=doc,
                email=getattr(c, "email", None),
                telefono=getattr(c, "telefono", None),
                nombre=getattr(c, "nombre", None),
                apellido_1=getattr(c, "apellido_1", None),
            )

        # 2) si no hay coincidencias → crear
        if not cliente:
            if forbid_inserts:
                return {
                    "status": "need_more_data",
                    "missing": ["cliente.id"],
                    "message": "Se indicó cliente.id o dirección.id; no se permite crear cliente nuevo. Proporciona un cliente existente."
                }
            cli_in = ClienteConContactoCreate(**cli_payload)
            try:
                cliente = crud_cliente.create(db, cliente_in=cli_in, empresa_id=empresa_id)
                if self.log:
                    self.log.info(
                        "create_orden_tool: cliente creado id=%s",
                        getattr(cliente, "id", None),
                    )
            except IntegrityError:
                db.rollback()
                if doc:
                    cliente = crud_cliente.get_by_doc(db, doc, empresa_id)
                if not cliente:
                    return {
                        "status": "need_more_data",
                        "missing": (["numero_documento"] if (doc in (None, "")) else []),
                        "message": (
                            "No pude crear el cliente: documento duplicado o NULL choca con la restricción única. "
                            "Indica un 'numero_documento' válido y vuelve a intentar."
                        ),
                    }

        # ------ Contacto (vincula user_id ↔ cliente_id) ------
        contacto = None
        try:
            existentes = crud_contacto.get_contactos_by_user(db, user_id=user_id) or []
            existentes = [
                ctt for ctt in existentes if str(ctt.cliente_id) == str(cliente.id)
            ]
            if existentes:
                contacto = existentes[0]
            else:
                contacto_in = ContactoCreate(
                    cliente_id=cliente.id,
                    user_id=user_id,
                    rol="principal",
                    principal=True,
                    email=c.email,
                    telefono=c.telefono,
                )
                contacto = crud_contacto.create_contacto(db, contacto_in=contacto_in)
            if self.log:
                self.log.info(
                    "create_orden_tool: contacto vinculado id=%s (user=%s, cliente=%s)",
                    getattr(contacto, "id", None),
                    user_id,
                    getattr(cliente, "id", None),
                )
        except Exception as e:
            try:
                db.rollback()
            except Exception:
                pass
            self.log.exception("create_orden_tool: error creando/vinculando contacto")
            return {"status": "error", "message": f"{e.__class__.__name__}: {e}"}

        # ------ Fecha/hora de ALTA de la ORDEN (now) ------
        tzname = self.ctx.get("timezone") or "UTC"
        try:
            tz = ZoneInfo(tzname)
        except Exception:
            tz = ZoneInfo("UTC")
        now = datetime.now(tz)
        fecha_orden = now.date()
        hora_inicio_orden = now.time().replace(second=0, microsecond=0)

        # ------ Fecha/hora PROGRAMADAS (de draft o args) para ASIGNACIÓN ------
        d_orden_any = refs.get("draft_orden") or {}
        d_orden = _as_dict(d_orden_any)

        raw_orden_any = kw.get("orden") or {}
        raw_orden = _as_dict(raw_orden_any)

        _fecha_in = getattr(args.orden, "fecha", None) or raw_orden.get("fecha") or d_orden.get("fecha")
        _hora_in  = getattr(args.orden, "hora_inicio", None) or raw_orden.get("hora_inicio") or d_orden.get("hora_inicio")

        if self.log:
            self.log.info(
                "create_orden_tool schedule inputs → fecha: args=%r raw=%r draft=%r | hora: args=%r raw=%r draft=%r",
                getattr(args.orden, "fecha", None), raw_orden.get("fecha"), d_orden.get("fecha"),
                getattr(args.orden, "hora_inicio", None), raw_orden.get("hora_inicio"), d_orden.get("hora_inicio"),
            )

        fecha_prog = _coerce_date(_fecha_in)
        hora_prog = _coerce_time(_hora_in)
       
        if not (fecha_prog and hora_prog):
            return {
                "status": "need_more_data",
                "missing": (["orden.fecha"] if not fecha_prog else []) + (["orden.hora_inicio"] if not hora_prog else []),
                "message": "Necesito la fecha y la hora de inicio programadas para crear la asignación.",
            }

        # Prioridad para zona: zona_id explícita -> nombre -> ctx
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
            if args.confirmado:
                first = (
                    db.query(ZonaGeografica.id)
                    .filter(ZonaGeografica.empresa_id == empresa_id)
                    .order_by(ZonaGeografica.nombre.asc())
                    .first()
                )
                if first:
                    zona_id_orden = first[0]
                    if self.log:
                        self.log.info(
                            "create_orden_tool: zona no indicada → usando fallback %s",
                            zona_id_orden,
                        )
                else:
                    return {
                        "status": "need_more_data",
                        "missing": [{"field": "orden.zona", "provided": str(zona_raw), "options": zona_res.get("options", [])}],
                        "message": zona_res.get("message", "Falta zona para la orden/asignación."),
                        "options": zona_res.get("options", []),
                    }
            else:
                return {
                    "status": "need_more_data",
                    "missing": [{"field": "orden.zona", "provided": str(zona_raw), "options": zona_res.get("options", [])}],
                    "message": zona_res.get("message", "Falta zona para la orden/asignación."),
                    "options": zona_res.get("options", []),
                }
        else:
            zona_id_orden = zona_res["id"]

        # ------ Dirección ------
        etiqueta_dir = ((getattr(args.direccion, "etiqueta", None) or "") 
                or f"{args.direccion.calle}, {args.direccion.numero_calle}")

        # intenta reutilizar
        direccion = _find_existing_direccion(
            db, cliente_id=cliente.id, empresa_id=empresa_id,
            etiqueta=etiqueta_dir or getattr(args.direccion, "etiqueta", None),
            calle=getattr(args.direccion, "calle", None),
            numero_calle=getattr(args.direccion, "numero_calle", None),
            poblacion=getattr(args.direccion, "poblacion", None),
            provincia=getattr(args.direccion, "provincia", None),
            codigo_postal=getattr(args.direccion, "codigo_postal", None),
        )
        if provided_direccion_id:
            direccion = db.get(DireccionCliente, provided_direccion_id)
            if not direccion or getattr(direccion, "cliente_id", None) != getattr(cliente, "id", None):
                return {"status": "error", "message": "La dirección indicada no existe o no pertenece al cliente."}
            forbid_inserts = True # refuerzo de la política
        if not direccion:
            if forbid_inserts:
                return {
                    "status": "need_more_data",
                    "missing": ["direccion.id"],
                    "message": "Se indicó cliente.id o dirección.id; no se permite crear dirección nueva. Selecciona una dirección existente."
                }
            dir_in = DireccionClienteCreate(
                cliente_id=cliente.id,
                etiqueta=etiqueta_dir,
                calle=args.direccion.calle,
                numero_calle=args.direccion.numero_calle,
                referencia=args.direccion.referencia,
                sector=args.direccion.sector,
                poblacion=args.direccion.poblacion,
                provincia=args.direccion.provincia,
                codigo_postal=args.direccion.codigo_postal,
                empresa_id=empresa_id,
            )
            try:
                direccion = crud_direccion_cliente.create(db, obj_in=dir_in, empresa_id=empresa_id)
                if self.log:
                    self.log.info(
                        "create_orden_tool: direccion creada id=%s",
                        getattr(direccion, "id", None),
                    )
            except IntegrityError:
                db.rollback()
                return {
                    "status": "error",
                    "message": "No pude crear la dirección (restricción o integridad fallida)."
                }
            # ------ Orden + detalles ------
            # (fecha/hora de alta = now)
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
            if self.log:
                self.log.info(
                    "create_orden_tool: orden creada id=%s (detalles=%s)",
                    getattr(orden, "id", None),
                    len(detalles),
                )

            # commit explícito por si los CRUD no confirman solos
            try:
                db.commit()
                if self.log:
                    self.log.info("create_orden_tool: commit OK")
            except Exception:
                pass
            try:
                db.refresh(orden)
            except Exception:
                pass

            # Verificación post-commit
            try:
                count = db.execute(
                    select(func.count())
                    .select_from(OrdenServicioModel)
                    .where(OrdenServicioModel.id == orden.id)
                ).scalar()
                if self.log:
                    self.log.info(
                        "create_orden_tool: post-commit check → orden %s existe? %s",
                        getattr(orden, "id", None),
                        bool(count),
                    )
            except Exception as e:
                if self.log:
                    self.log.warning(
                        "create_orden_tool: post-commit check falló: %s", e
                    )

            # ------ ServicioAsignado (único por orden) ------
            asignacion_id = None
            asignacion_echo = None
            try:
                existing = crud_servicio_asignado.get_by_orden(db, orden_id=orden.id)
                if existing:
                    asignacion_id = str(existing.id)
                    if self.log:
                        self.log.info(
                            "create_orden_tool: ya existía servicio_asignado id=%s para orden=%s",
                            asignacion_id, getattr(orden, "id", None)
                        )
                else:
                    if not detalles:
                        if self.log:
                            self.log.warning("create_orden_tool: sin detalles → no se crea servicio_asignado")
                    else:
                        tipo_servicio_id = detalles[0].servicio_id  # por restricción UNIQUE en orden_id
                        # NUEVO: duración calculada automáticamente
                        duracion_total = _compute_duracion_total(
                            db, empresa_id, detalles,
                            default_min=int(self.ctx.get("duracion_total_default", 120))
                        )
                        asignacion_in = ServicioAsignadoCreate(
                            zona_id=zona_id_orden,
                            tipo_servicio_id=tipo_servicio_id,
                            fecha=fecha_prog,
                            hora_inicio=hora_prog,
                            duracion_total=int(duracion_total),
                            estado_validacion=EstadoValidacion.valido,  # se recalcula abajo
                            estado_confirmacion="pendiente",
                            orden_id=orden.id,
                        )
                        # Validar disponibilidad antes de crear
                        estado_val = crud_servicio_asignado.validar_asignacion(
                            db=db,
                            empresa_id=empresa_id,
                            asignacion=asignacion_in
                        )
                        # Crear con el estado de validación resultante
                        asignacion_final = asignacion_in.model_copy(
                            update={"estado_validacion": estado_val}
                        )
                        asignacion = crud_servicio_asignado.create(
                            db=db, obj_in=asignacion_final, empresa_id=empresa_id
                        )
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
                        if self.log:
                            self.log.info(
                                "create_orden_tool: servicio_asignado creado id=%s (validación=%s, duración=%s)",
                                asignacion_id, estado_val, duracion_total
                            )

            except Exception as e:
                try:
                    db.rollback()
                except Exception:
                    pass
                if self.log:
                    self.log.exception("create_orden_tool: ERROR creando servicio_asignado")

            echo = {
                "cliente": {
                    "id": str(getattr(cliente, "id", "")),
                    "nombre": c.nombre,
                    "apellido_1": c.apellido_1,
                    "apellido_2": c.apellido_2,
                    "email": c.email,
                    "user_id": str(getattr(c, "user_id", None) or user_id or ""),
                },
                "direccion": {
                    "id": str(getattr(direccion, "id", "")),
                    "calle": args.direccion.calle,
                    "numero_calle": args.direccion.numero_calle,
                    "etiqueta": args.direccion.etiqueta,
                },
                # Orden = alta (now)
                "orden": {
                    "id": str(getattr(orden, "id", "")),
                    "observaciones": args.orden.observaciones,
                    "fecha": str(fecha_orden),
                    "hora_inicio": str(hora_inicio_orden),
                    "zona_id": str(zona_id_orden),
                },
                "asignacion": asignacion_echo or {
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

            # --- EMAIL: notificar alta de servicio ---
            try:
                email_to = "agv@berocam.es"

                # Construye un texto legible para el template
                texto_servicio = (
                    f"Orden {echo['orden']['id']} registrada para {echo['cliente']['nombre']} "
                    f"{echo['cliente']['apellido_1']} {echo['cliente']['apellido_2'] or ''}. "
                    f"Programado: {echo['asignacion'].get('fecha','')} "
                    f"{echo['asignacion'].get('hora_inicio','')}. "
                    f"Dirección: {echo['direccion'].get('etiqueta') or (echo['direccion']['calle'] + ' ' + str(echo['direccion']['numero_calle']))}."
                ).strip()

                if self.log:
                    self.log.info("✉️ texto_servicio=%r (len=%d)", texto_servicio, len(texto_servicio))

                email_data = generate_new_service_email(email_to=email_to, texto_servicio=texto_servicio)
                
                if self.log:
                    self.log.info("📧 Enviando correo de alta de servicio a %s", email_to)

                # Envía por Graph
                send_email(
                    email_to=email_to,  # string
                    subject="Registro de solicitud de Servicio",
                    html_content=email_data.html_content,  # string
                )
            except Exception as email_err:
                # No tumbes el flujo si falla el correo
                if self.log:
                    self.log.error("❌ Error enviando correo de alta: %s", email_err, exc_info=True)
            # --- /EMAIL ---

            if self.log:
                self.log.info(
                    "create_orden_tool OK cliente=%s dir=%s orden=%s asignacion=%s",
                    echo["cliente"]["id"],
                    echo["direccion"]["id"],
                    echo["orden"]["id"],
                    (echo.get("asignacion") or {}).get("id"),
                )

            return {
                "status": "ok",
                "cliente_id": str(cliente.id),
                "contacto_id": str(getattr(contacto, "id", "")),
                "direccion_id": str(direccion.id),
                "orden_id": str(orden.id),
                "asignacion_id": asignacion_id,
                "echo": echo,
            }

        try:
            db.rollback()
            if self.log:
                self.log.exception(
                    "create_orden_tool: ERROR persistiendo (rollback hecho)"
                )
            return {"status": "error", "message": f"{e.__class__.__name__}: {e}"}
        except Exception:
            pass
        if self.log:
            self.log.error("create_orden_tool ERROR: %s", e, exc_info=True)
        return {"status": "error", "message": f"{e.__class__.__name__}: {e}"}

    def as_tools(self) -> List[Any]:
        return [
            StructuredTool.from_function(
                name="create_orden_tool",
                description=(
                    "Crea una orden completa (cliente → dirección → orden con servicios). "
                    "Además crea la asignación programada (servicio_asignado) con la fecha/hora del usuario. "
                    "Requiere confirmación. Acepta servicio_id como UUID o como nombre del catálogo."
                ),
                func=self._create_orden,
                args_schema=CreateOrdenArgs,
                metadata={
                    "allow": [["address_available", "client_available", "order_available"]],
                    "write" : True,
                    # "forbid": [["orden_creada"]],
                    "dedupe": True,
                    "policies": [["todo_reunido_y_confirmado"]],
                    "needs_confirmation": True,
                    "accepts_service_name": True,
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
