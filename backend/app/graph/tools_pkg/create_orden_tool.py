# app/graph/tools_pkg/create_orden_tool.py
from __future__ import annotations
from typing import Any, Dict, List, Optional, Union, Tuple
from uuid import UUID
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from datetime import datetime
from sqlalchemy.exc import IntegrityError
from langchain_core.tools import StructuredTool
from zoneinfo import ZoneInfo  # timezone

from app.graph.tools_schemas.orders import CreateOrdenArgs

# CRUD y esquemas de negocio
from app.schemas.cliente import ClienteConContactoCreate
from app.schemas.direccion_cliente import DireccionClienteCreate
from app.schemas.detalle_orden_servicio import DetalleOrdenServicioCreate
from app.schemas.orden_servicio import OrdenServicioCreate
from app.schemas.contacto import ContactoCreate

from app.crud.contacto import crud_contacto
from app.crud.cliente import crud_cliente
from app.crud.direccion_cliente import crud_direccion_cliente
from app.crud.orden_servicio import crud_orden_servicio

# Modelos
from app.models.servicio import Servicio
from app.models.orden_servicio import OrdenServicio as OrdenServicioModel
from app.models.zona_geografica import ZonaGeografica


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
        if not kw.get("servicios") and refs.get("draft_servicios"):
            kw["servicios"] = refs["draft_servicios"]
        if "orden" not in kw:
            obs = (refs.get("draft_orden") or {}).get("observaciones")
            kw["orden"] = {"observaciones": obs}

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
        doc = None
        try:
            v = getattr(c, "numero_documento", None)
            doc = v.strip() if isinstance(v, str) else v
        except Exception:
            doc = getattr(c, "numero_documento", None)

        if doc:
            cliente = crud_cliente.get_by_doc(db, doc, empresa_id)

        if not cliente:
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

        # ------ Fecha/hora actuales y zona_id ------
        tzname = self.ctx.get("timezone") or "UTC"
        try:
            tz = ZoneInfo(tzname)
        except Exception:
            tz = ZoneInfo("UTC")
        now = datetime.now(tz)
        fecha_orden = now.date()
        hora_inicio_orden = now.time().replace(second=0, microsecond=0)

        # Prioridad para zona: zona_id explícita -> nombre -> ctx
        zona_raw = (
            getattr(args.orden, "zona_id", None)
            or zona_name_raw
            or self.ctx.get("zona_id")
            or self.ctx.get("zona_nombre")
        )
        zona_res = _resolve_zona_id(db, empresa_id, zona_raw)
        if not zona_res.get("ok"):
            # Fallback: si ya confirmó, usar la primera zona por nombre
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
                        "message": zona_res.get("message", "Falta zona para la orden."),
                        "options": zona_res.get("options", []),
                    }
            else:
                return {
                    "status": "need_more_data",
                    "missing": [{"field": "orden.zona", "provided": str(zona_raw), "options": zona_res.get("options", [])}],
                    "message": zona_res.get("message", "Falta zona para la orden."),
                    "options": zona_res.get("options", []),
                }
        else:
            zona_id_orden = zona_res["id"]

        # ------ Dirección ------
        etiqueta_dir = (
            (getattr(args.direccion, "etiqueta", None) or "") or
            f"{args.direccion.calle}, {args.direccion.numero_calle}"
        )
        dir_in = DireccionClienteCreate(
            etiqueta=etiqueta_dir,
            calle=args.direccion.calle,
            numero_calle=args.direccion.numero_calle,
            referencia=args.direccion.referencia,
            sector=args.direccion.sector,
            poblacion=args.direccion.poblacion,
            provincia=args.direccion.provincia,
            codigo_postal=args.direccion.codigo_postal,
            cliente_id=cliente.id,
            empresa_id=empresa_id,
        )
        try:
            direccion = crud_direccion_cliente.create(db, obj_in=dir_in, empresa_id=empresa_id)
            if self.log:
                self.log.info(
                    "create_orden_tool: direccion creada id=%s",
                    getattr(direccion, "id", None),
                )

            # ------ Orden + detalles ------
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
                "orden": {
                    "id": str(getattr(orden, "id", "")),
                    "observaciones": args.orden.observaciones,
                    "fecha": str(fecha_orden),
                    "hora_inicio": str(hora_inicio_orden),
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

            if self.log:
                self.log.info(
                    "create_orden_tool OK cliente=%s dir=%s orden=%s",
                    echo["cliente"]["id"],
                    echo["direccion"]["id"],
                    echo["orden"]["id"],
                )

            return {
                "status": "ok",
                "cliente_id": str(cliente.id),
                "contacto_id": str(getattr(contacto, "id", "")),
                "direccion_id": str(direccion.id),
                "orden_id": str(orden.id),
                "echo": echo,
            }

        except Exception as e:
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
                    "Requiere confirmación. Acepta servicio_id como UUID o como nombre del catálogo."
                ),
                func=self._create_orden,
                args_schema=CreateOrdenArgs,
                metadata={
                    "allow": [["address_available", "client_available", "order_available"]],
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
                    },
                },
            )
        ]


def build_tools(ctx: Dict[str, Any]) -> List[Any]:
    return CreateOrdenTools(ctx).as_tools()
