# from __future__ import annotations
# from typing import Any, Dict, List, Optional, Union, Tuple
# from uuid import UUID
# from sqlalchemy import select, func
# from sqlalchemy.orm import Session
# from datetime import datetime
# from sqlalchemy.exc import IntegrityError
# from langchain_core.tools import StructuredTool
# from zoneinfo import ZoneInfo  # timezone
# from datetime import time as dtime, date as ddate
# import re
# from app.utils import send_email, generate_new_service_email

# from app.graph.tools_schemas.orders import CreateOrdenArgs
# # Política: si llega cliente.id o direccion.id, NO insertamos cliente ni dirección.

# # CRUD y esquemas de negocio
# from app.schemas.cliente import ClienteConContactoCreate
# from app.schemas.direccion_cliente import DireccionClienteCreate
# from app.schemas.detalle_orden_servicio import DetalleOrdenServicioCreate
# from app.schemas.orden_servicio import OrdenServicioCreate
# from app.schemas.contacto import ContactoCreate
# from app.schemas.servicio_asignado import ServicioAsignadoCreate, EstadoValidacion

# from app.crud.contacto import crud_contacto
# from app.crud.cliente import crud_cliente
# from app.crud.direccion_cliente import crud_direccion_cliente
# from app.crud.orden_servicio import crud_orden_servicio
# from app.crud.servicio_asignado import crud_servicio_asignado

# # Modelos
# from app.models.servicio import Servicio
# from app.models.orden_servicio import OrdenServicio as OrdenServicioModel
# from app.models.zona_geografica import ZonaGeografica
# from app.models.cliente import Cliente
# from app.models.direccion_cliente import DireccionCliente


# # ========================= Helpers generales =========================

# def _normalize_phone(s: Optional[str]) -> Optional[str]:
#     if not s:
#         return None
#     return "".join(ch for ch in str(s) if ch.isdigit())


# def _normalize_str(s: Optional[str]) -> Optional[str]:
#     return s.strip().lower() if isinstance(s, str) else None


# def _ctx_email_phone(ctx: Dict[str, Any]) -> Tuple[Optional[str], Optional[str]]:
#     """
#     Obtiene email/teléfono del contexto si existen (views.user o user_ctx).
#     No pisa valores explícitos del cliente, solo sirve como fallback.
#     """
#     email = None
#     telefono = None
#     views = ctx.get("views") or {}
#     user_view = views.get("user") or {}
#     email = user_view.get("email") or email
#     telefono = user_view.get("telefono") or telefono

#     # user_ctx opcional
#     uctx = ctx.get("user_ctx") or {}
#     email = uctx.get("email") or email
#     telefono = uctx.get("telefono") or telefono

#     # normalización
#     email = email.strip() if isinstance(email, str) and email.strip() else None
#     telefono = _normalize_phone(telefono)

#     return email, telefono


# def _format_cliente_option(cli: Cliente) -> Dict[str, str]:
#     label = f"{(cli.nombre or '').strip()} {(cli.apellido_1 or '').strip()} · {cli.email or ''} · {cli.telefono or ''}".strip()
#     return {"id": str(cli.id), "label": label}


# def _candidate_clientes(
#     db: Session, empresa_id: UUID, ctx: Dict[str, Any], *,
#     nombre: Optional[str] = None,
#     apellido_1: Optional[str] = None,
#     email: Optional[str] = None,
#     telefono: Optional[str] = None,
#     user_id: Optional[UUID] = None,
# ) -> List[Dict[str, str]]:
#     seen: set = set()
#     out: List[Dict[str, str]] = []

#     # Por user/contacto
#     try:
#         if user_id:
#             contactos = crud_contacto.get_contactos_by_user(db, user_id=user_id) or []
#             for ct in contactos:
#                 c = db.get(Cliente, ct.cliente_id)
#                 if c and c.empresa_id == empresa_id and str(c.id) not in seen:
#                     seen.add(str(c.id))
#                     out.append(_format_cliente_option(c))
#     except Exception:
#         pass

#     # Por email
#     if email:
#         rows = db.query(Cliente).filter(
#             Cliente.empresa_id == empresa_id,
#             func.lower(Cliente.email) == func.lower(email)
#         ).order_by(Cliente.fecha_alta.desc()).all()
#         for c in rows:
#             if str(c.id) not in seen:
#                 seen.add(str(c.id))
#                 out.append(_format_cliente_option(c))

#     # Por teléfono
#     tel = _normalize_phone(telefono)
#     if tel:
#         rows = db.query(Cliente).filter(
#             Cliente.empresa_id == empresa_id,
#             Cliente.telefono == tel
#         ).order_by(Cliente.fecha_alta.desc()).all()
#         for c in rows:
#             if str(c.id) not in seen:
#                 seen.add(str(c.id))
#                 out.append(_format_cliente_option(c))

#     # Por nombre + apellido
#     if nombre:
#         q = db.query(Cliente).filter(
#             Cliente.empresa_id == empresa_id,
#             func.lower(Cliente.nombre) == func.lower(nombre)
#         )
#         if apellido_1:
#             q = q.filter(func.lower(Cliente.apellido_1) == func.lower(apellido_1))
#         for c in q.order_by(Cliente.fecha_alta.desc()).limit(10).all():
#             if str(c.id) not in seen:
#                 seen.add(str(c.id))
#                 out.append(_format_cliente_option(c))

#     # Los traídos en views.address.clients_list
#     try:
#         views = ctx.get("views") or {}
#         ids = (views.get("address") or {}).get("clients_list") or []
#         for cid in ids:
#             c = db.get(Cliente, UUID(str(cid)))
#             if c and c.empresa_id == empresa_id and str(c.id) not in seen:
#                 seen.add(str(c.id))
#                 out.append(_format_cliente_option(c))
#     except Exception:
#         pass

#     return out


# def _candidate_direcciones(
#     db: Session, empresa_id: UUID, cliente_id: UUID
# ) -> List[Dict[str, str]]:
#     out: List[Dict[str, str]] = []
#     if not cliente_id:
#         return out
#     dirs = db.query(DireccionCliente).filter(
#         DireccionCliente.empresa_id == empresa_id,
#         DireccionCliente.cliente_id == cliente_id
#     ).order_by(DireccionCliente.id.desc()).all()
#     for d in dirs:
#         etiqueta = d.etiqueta or f"{d.calle or ''} {d.numero_calle or ''}".strip()
#         out.append({"id": str(d.id), "label": etiqueta})
#     return out


# def _find_existing_cliente(
#     db: Session, empresa_id: UUID, *,
#     tipo_documento: Optional[str],
#     numero_documento: Optional[str],
#     email: Optional[str],
#     telefono: Optional[str],
#     nombre: Optional[str],
#     apellido_1: Optional[str],
#     log=None
# ) -> Optional[Cliente]:
#     # 1) por documento (único)
#     doc = (numero_documento or "").strip() if numero_documento else None
#     if doc:
#         cli = db.query(Cliente).filter(
#             Cliente.numero_documento == doc,
#             Cliente.empresa_id == empresa_id
#         ).first()
#         if cli:
#             if log:
#                 log.info("orden_upsert_tool: cliente detectado por documento=%s", doc)
#             return cli

#     # 2) por email exacto (case-insensitive)
#     if email:
#         rows = (
#             db.query(Cliente)
#             .filter(
#                 func.lower(Cliente.email) == func.lower(email),
#                 Cliente.empresa_id == empresa_id,
#             )
#             .order_by(Cliente.fecha_alta.desc())
#         ).all()
#         if len(rows) == 1:
#             if log:
#                 log.info("orden_upsert_tool: cliente detectado por email=%s", email)
#             return rows[0]
#         if len(rows) > 1 and nombre:
#             nn, na = _normalize_str(nombre), _normalize_str(apellido_1)
#             for r in rows:
#                 if _normalize_str(r.nombre) == nn and (
#                     _normalize_str(r.apellido_1) == na if na else True
#                 ):
#                     if log:
#                         log.info(
#                             "orden_upsert_tool: cliente detectado por email+nombre=%s/%s",
#                             email,
#                             nombre,
#                         )
#                     return r

#     # 3) por teléfono normalizado
#     tel = _normalize_phone(telefono)
#     if tel:
#         rows = (
#             db.query(Cliente)
#             .filter(Cliente.telefono == tel, Cliente.empresa_id == empresa_id)
#             .order_by(Cliente.fecha_alta.desc())
#         ).all()
#         if len(rows) == 1:
#             if log:
#                 log.info("orden_upsert_tool: cliente detectado por telefono=%s", tel)
#             return rows[0]
#         if len(rows) > 1 and nombre:
#             nn, na = _normalize_str(nombre), _normalize_str(apellido_1)
#             for r in rows:
#                 if _normalize_str(r.nombre) == nn and (
#                     _normalize_str(r.apellido_1) == na if na else True
#                 ):
#                     if log:
#                         log.info(
#                             "orden_upsert_tool: cliente detectado por telefono+nombre=%s/%s",
#                             tel,
#                             nombre,
#                         )
#                     return r

#     return None


# def _find_existing_direccion(
#     db: Session,
#     cliente_id: UUID,
#     empresa_id: UUID,
#     *,
#     etiqueta: Optional[str],
#     calle: Optional[str],
#     numero_calle: Optional[int],
#     poblacion: Optional[str],
#     provincia: Optional[str],
#     codigo_postal: Optional[str],
# ) -> Optional[DireccionCliente]:
#     q = db.query(DireccionCliente).filter(
#         DireccionCliente.cliente_id == cliente_id, DireccionCliente.empresa_id == empresa_id
#     )
#     if calle:
#         q = q.filter(func.lower(DireccionCliente.calle) == func.lower(calle))
#     if numero_calle is not None:
#         q = q.filter(DireccionCliente.numero_calle == numero_calle)
#     if poblacion:
#         q = q.filter(func.lower(DireccionCliente.poblacion) == func.lower(poblacion))
#     if provincia:
#         q = q.filter(func.lower(DireccionCliente.provincia) == func.lower(provincia))
#     if codigo_postal:
#         q = q.filter(func.lower(DireccionCliente.codigo_postal) == func.lower(codigo_postal))
#     rows = q.order_by(DireccionCliente.id.desc()).all()
#     if not rows:
#         return None
#     if etiqueta:
#         for r in rows:
#             if _normalize_str(r.etiqueta) == _normalize_str(etiqueta):
#                 return r
#     return rows[0]


# def _is_uuid_like(v: Union[str, UUID]) -> bool:
#     if isinstance(v, UUID):
#         return True
#     try:
#         UUID(str(v))
#         return True
#     except Exception:
#         return False


# def _to_uuid(v: Union[str, UUID]) -> Optional[UUID]:
#     if isinstance(v, UUID):
#         return v
#     try:
#         return UUID(str(v))
#     except Exception:
#         return None


# # --- Coerción de importes tipo "RD$ 4,300.00" a número ---
# def _coerce_amount(v: Any) -> Optional[Union[int, float]]:
#     if v is None:
#         return None
#     if isinstance(v, (int, float)):
#         return v
#     s = str(v)
#     m = re.search(r"(\d+(?:[.,]\d{1,2})?)", s)
#     if not m:
#         return None
#     num = m.group(1)
#     if "," in num and "." in num:
#         if num.rfind(",") > num.rfind("."):
#             num = num.replace(".", "").replace(",", ".")
#         else:
#             num = num.replace(",", "")
#     elif "," in num:
#         num = num.replace(".", "").replace(",", ".")
#     else:
#         num = num.replace(",", "")
#     try:
#         val = float(num)
#         return int(val) if val.is_integer() else val
#     except Exception:
#         return None


# # ========================= Normalización de entradas flexibles =========================

# def _best_match_address_id_from_views(ctx: Dict[str, Any], raw: str) -> Optional[str]:
#     """Intenta mapear un texto tipo 'Calle Adelfas 12' al id en views.address.address_list."""
#     try:
#         if not raw or not raw.strip():
#             return None
#         query = _normalize_str(raw) or ""
#         address_view = (ctx.get("views") or {}).get("address") or {}
#         items = address_view.get("address_list") or []
#         best_id = None
#         best_score = 0
#         for it in items:
#             text = _normalize_str(it.get("text") or "") or ""
#             if not text:
#                 continue
#             if query in text:
#                 score = len(query)
#             elif text in query:
#                 score = len(text)
#             else:
#                 common = sum(1 for w in query.split() if w and w in text)
#                 score = common
#             if score > best_score:
#                 best_score = score
#                 best_id = it.get("id")
#         return best_id
#     except Exception:
#         return None


# def _parse_street_and_number(raw: str) -> Tuple[Optional[str], Optional[int]]:
#     """
#     Extrae (calle, numero) de strings como:
#     - 'Calle Adelfas 12'
#     - 'Adelfas, 12'
#     - 'C/ Lirios, 48'
#     """
#     if not isinstance(raw, str):
#         return None, None
#     s = raw.strip()
#     m = re.match(r"^\s*([^\d,]+?)[, ]+\s*(\d{1,5})\s*$", s)
#     if m:
#         street = m.group(1).strip()
#         num = int(m.group(2))
#         return street, num
#     m = re.match(r"^\s*([^\d]+?)\s+(\d{1,5})\s*$", s)
#     if m:
#         street = m.group(1).strip().strip(",")
#         num = int(m.group(2))
#         return street, num
#     return None, None


# def _pre_normalize_incoming(kw: Dict[str, Any], ctx: Dict[str, Any]) -> Dict[str, Any]:
#     """
#     Acepta formas "blandas" desde el LLM y las convierte a lo que espera CreateOrdenArgs (de forma laxa):
#       - cliente: str -> {"nombre": ...}
#       - direccion_id top-level -> direccion.id
#       - direccion: str -> {"id": <match en views>} o parsea "calle"/"numero_calle" o etiqueta
#       - servicios: str | [str] | [dict]
#       - mapea top-level fecha/hora/zona hacia orden.{fecha,hora_inicio,zona}
#     """
#     data = dict(kw or {})

#     # direccion_id top-level → direccion.id
#     if "direccion_id" in data and data.get("direccion_id"):
#         data["direccion"] = {"id": data["direccion_id"]}
#         data.pop("direccion_id", None)

#     # cliente
#     c = data.get("cliente")
#     if isinstance(c, str) and c.strip():
#         data["cliente"] = {"nombre": c.strip()}

#     # direccion
#     d = data.get("direccion")
#     if isinstance(d, str) and d.strip():
#         raw = d.strip()
#         match_id = _best_match_address_id_from_views(ctx, raw)
#         if match_id:
#             data["direccion"] = {"id": match_id}
#         else:
#             calle, numero = _parse_street_and_number(raw)
#             payload: Dict[str, Any] = {}
#             if calle:
#                 payload["calle"] = calle
#             if numero is not None:
#                 payload["numero_calle"] = numero
#             if payload:
#                 data["direccion"] = payload
#             else:
#                 data["direccion"] = {"etiqueta": raw}

#     # servicios (top-level)
#     srv = data.get("servicios")
#     if isinstance(srv, str) and srv.strip():
#         data["servicios"] = [{"servicio_id": srv.strip(), "cantidad": 1}]
#     elif isinstance(srv, list):
#         norm = []
#         for it in srv:
#             if isinstance(it, str):
#                 norm.append({"servicio_id": it.strip(), "cantidad": 1})
#             elif isinstance(it, dict):
#                 norm.append(it)
#         if norm:
#             data["servicios"] = norm

#     # orden (string → observaciones)
#     o = data.get("orden")
#     if isinstance(o, str) and o.strip():
#         data["orden"] = {"observaciones": o.strip()}

#     # mapeo top-level fecha/hora/zona → orden.*
#     if "fecha" in data or "hora_inicio" in data or "zona" in data or "zona_id" in data or "zona_nombre" in data:
#         data.setdefault("orden", {})
#         if data.get("fecha"):
#             data["orden"]["fecha"] = data.pop("fecha")
#         if data.get("hora_inicio"):
#             data["orden"]["hora_inicio"] = data.pop("hora_inicio")
#         if data.get("zona_id") or data.get("zona"):
#             data["orden"]["zona"] = data.get("zona_id") or data.get("zona")
#             data.pop("zona_id", None)
#             data.pop("zona", None)
#         if data.get("zona_nombre"):
#             data["orden"]["zona"] = data.pop("zona_nombre")

#     # alias: hora → hora_inicio
#     if data.get("hora") and not data.get("hora_inicio"):
#         data.setdefault("orden", {})
#         data["orden"]["hora_inicio"] = data.pop("hora")
#     if isinstance(data.get("orden"), dict):
#         o = data["orden"]
#         if o.get("hora") and not o.get("hora_inicio"):
#             o["hora_inicio"] = o.pop("hora")

#     # [STEP2] elevar servicios desde orden.* si no hay top-level
#     if isinstance(data.get("orden"), dict) and not data.get("servicios"):
#         o = data["orden"]
#         if "servicios" in o and o["servicios"] is not None:
#             norm = []
#             for it in o["servicios"] or []:
#                 if isinstance(it, str):
#                     norm.append({"servicio_id": it.strip(), "cantidad": 1})
#                 elif isinstance(it, dict):
#                     sid = (
#                         it.get("servicio_id")
#                         or it.get("id")
#                         or it.get("servicio")
#                         or it.get("nombre")
#                     )
#                     pu = (
#                         it.get("precio_unitario")
#                         if it.get("precio_unitario") is not None
#                         else (it.get("precio") or it.get("importe"))
#                     )
#                     if isinstance(pu, str):
#                         pu = _coerce_amount(pu)
#                     tot = it.get("total") or it.get("costo") or it.get("importe_total")
#                     if isinstance(tot, str):
#                         tot = _coerce_amount(tot)
#                     norm.append({
#                         "servicio_id": sid,
#                         "cantidad": int(it.get("cantidad") or it.get("habitaciones") or 1),
#                         "descripcion": it.get("descripcion"),
#                         "precio_unitario": pu,
#                         "total": tot,
#                     })
#             if norm:
#                 data["servicios"] = norm
#         elif "servicio" in o and o["servicio"] is not None:
#             svc = o["servicio"]
#             if isinstance(svc, list):
#                 out = []
#                 for s in svc:
#                     if isinstance(s, str):
#                         out.append({"servicio_id": s.strip(), "cantidad": 1})
#                     else:
#                         sid = s.get("servicio_id") or s.get("nombre") or s.get("id") or s.get("servicio")
#                         out.append({"servicio_id": sid, "cantidad": int(s.get("cantidad") or s.get("habitaciones") or 1)})
#                 data["servicios"] = out
#             elif isinstance(svc, dict):
#                 sid = svc.get("servicio_id") or svc.get("nombre") or svc.get("id") or svc.get("servicio")
#                 data["servicios"] = [{"servicio_id": sid, "cantidad": int(svc.get("cantidad") or svc.get("habitaciones") or 1)}]
#             else:
#                 data["servicios"] = [{"servicio_id": str(svc), "cantidad": 1}]

#     # [STEP2] mapear precio global de la orden → precio_unitario si no viene en servicios
#     if isinstance(data.get("orden"), dict):
#         o = data["orden"]
#         precio_global = o.get("precio") or o.get("importe") or o.get("precio_total")
#         if precio_global and isinstance(data.get("servicios"), list) and data["servicios"]:
#             monto = _coerce_amount(precio_global)
#             if monto is not None:
#                 for s in data["servicios"]:
#                     if isinstance(s, dict) and not any(
#                         (k in s and s[k] not in (None, "")) for k in ("precio_unitario", "precio", "importe")
#                     ):
#                         s["precio_unitario"] = monto

#     return data



# # ========================= Servicios y zona =========================

# def _resolve_servicios_to_detalles(
#     db: Session, empresa_id: UUID, raw_servicios: List[Dict[str, Any]]
# ) -> Dict[str, Any]:
#     suggestions_q = (
#         db.query(Servicio.nombre)
#         .filter(Servicio.empresa_id == empresa_id, Servicio.activo == True)
#         .order_by(Servicio.nombre.asc())
#         .limit(12)
#     )
#     name_suggestions = [row[0] for row in suggestions_q.all()]

#     if not raw_servicios:
#         return {
#             "ok": False,
#             "status": "need_more_data",
#             "missing": ["orden.servicios"],
#             "message": "Faltan servicios. Indica al menos un servicio (id o nombre) y su precio_unitario (alias: precio/importe).",
#             "options": name_suggestions,
#         }

#     detalles: List[DetalleOrdenServicioCreate] = []
#     missing: List[Dict[str, Any]] = []

#     for i, item in enumerate(raw_servicios):
#         raw_sid = (
#             item.get("servicio_id")
#             or item.get("id")
#             or item.get("servicio")
#             or item.get("nombre")
#         )
#         sid_uuid: Optional[UUID] = None

#         if _is_uuid_like(raw_sid):
#             sid_uuid = _to_uuid(raw_sid)
#         else:
#             name = (str(raw_sid or "")).strip()
#             if name:
#                 hit = (
#                     db.query(Servicio)
#                     .filter(
#                         Servicio.empresa_id == empresa_id,
#                         Servicio.activo == True,
#                         func.lower(Servicio.nombre) == func.lower(name),
#                     )
#                     .first()
#                 )
#                 if not hit:
#                     hit = (
#                         db.query(Servicio)
#                         .filter(
#                             Servicio.empresa_id == empresa_id,
#                             Servicio.activo == True,
#                             Servicio.nombre.ilike(f"%{name}%"),
#                         )
#                         .first()
#                     )
#                 if hit:
#                     sid_uuid = hit.id

#         if not sid_uuid:
#             missing.append(
#                 {
#                     "field": f"servicios[{i}].servicio_id",
#                     "provided": str(raw_sid),
#                     "options": name_suggestions,
#                 }
#             )
#             continue

#         precio_unitario = (
#             item.get("precio_unitario")
#             if item.get("precio_unitario") is not None
#             else (item.get("precio") or item.get("importe"))
#         )
#         if isinstance(precio_unitario, str):
#             precio_unitario = _coerce_amount(precio_unitario)

#         total = item.get("total") or item.get("costo") or item.get("importe_total")
#         if isinstance(total, str):
#             total = _coerce_amount(total)

#         detalles.append(
#             DetalleOrdenServicioCreate(
#                 servicio_id=sid_uuid,
#                 cantidad=int(item.get("cantidad") or item.get("habitaciones") or 1),
#                 descripcion=item.get("descripcion"),
#                 precio_unitario=precio_unitario,
#                 total=total,
#             )
#         )

#     if missing:
#         return {
#             "ok": False,
#             "status": "need_more_data",
#             "missing": missing,
#             "message": (
#                 "No pude reconocer uno o más servicios. "
#                 "Indica el nombre exacto del catálogo o elige una de las opciones."
#             ),
#             "options": name_suggestions,
#         }

#     if not detalles:
#         return {
#             "ok": False,
#             "status": "need_more_data",
#             "missing": ["orden.servicios"],
#             "message": "No hay detalles válidos de servicios. Proporciona al menos uno.",
#             "options": name_suggestions,
#         }

#     return {"ok": True, "detalles": detalles}


# def _resolve_zona_id(
#     db: Session, empresa_id: UUID, raw: Union[str, UUID, None]
# ) -> Dict[str, Any]:
#     """
#     Devuelve:
#       OK: {"ok": True, "id": UUID}
#       FALTA INFO: {"ok": False, "message": "...", "options": [nombres]}
#     Reglas extra:
#       - Si no viene nombre y la empresa tiene una sola zona, usarla.
#     """
#     zonas = (
#         db.query(ZonaGeografica)
#         .filter(ZonaGeografica.empresa_id == empresa_id)
#         .order_by(ZonaGeografica.nombre.asc())
#         .all()
#     )
#     suggestions = [z.nombre for z in zonas]

#     if raw is None or str(raw).strip() == "":
#         if len(zonas) == 1:
#             return {"ok": True, "id": zonas[0].id}
#         return {
#             "ok": False,
#             "message": "Falta la zona. Indica el nombre exacto o elige una opción.",
#             "options": suggestions,
#         }

#     if _is_uuid_like(raw):
#         return {"ok": True, "id": _to_uuid(raw)}

#     name = str(raw).strip()
#     hit = next((z for z in zonas if z.nombre.strip().lower() == name.lower()), None)
#     if not hit:
#         hit = next((z for z in zonas if name.lower() in z.nombre.strip().lower()), None)
#     if hit:
#         return {"ok": True, "id": hit.id}

#     return {
#         "ok": False,
#         "message": "No pude reconocer la zona. Indica el nombre exacto o elige una opción.",
#         "options": suggestions,
#     }


# def _as_dict(x):
#     try:
#         if hasattr(x, "model_dump"):
#             return x.model_dump(mode="json")
#         if hasattr(x, "dict"):
#             return x.dict()
#     except Exception:
#         pass
#     return x if isinstance(x, dict) else {}


# def _coerce_date(v):
#     if isinstance(v, ddate):
#         return v
#     if isinstance(v, str) and v.strip():
#         s = v.strip()
#         for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
#             try:
#                 return datetime.strptime(s, fmt).date()
#             except Exception:
#                 pass
#     return None


# def _coerce_time(v):
#     if isinstance(v, dtime):
#         return v
#     if isinstance(v, str) and v.strip():
#         s = v.strip()
#         for fmt in ("%H:%M", "%H:%M:%S"):
#             try:
#                 return datetime.strptime(s, fmt).time().replace(microsecond=0)
#             except Exception:
#                 pass
#     return None


# # ----------------- Cálculo automático de duración -----------------

# def _safe_int(v) -> Optional[int]:
#     try:
#         return int(v)
#     except Exception:
#         return None


# def _lookup_servicio_duracion_min(db: Session, empresa_id: UUID, servicio_id: UUID) -> Optional[int]:
#     serv = db.query(Servicio).filter(
#         Servicio.empresa_id == empresa_id, Servicio.id == servicio_id
#     ).first()
#     if not serv:
#         return None

#     for attr in (
#         "duracion_minutos",
#         "duracion",
#         "tiempo_estimado_min",
#         "tiempo_estimado",
#         "duracion_estimada_min",
#         "duracion_estimada",
#     ):
#         if hasattr(serv, attr):
#             val = getattr(serv, attr)
#             n = _safe_int(val)
#             if n and n > 0:
#                 return n

#     base = None
#     per_unit = None
#     for attr in ("duracion_base_min", "duracion_base_minutos", "duracion_base"):
#         if hasattr(serv, attr):
#             base = _safe_int(getattr(serv, attr)) or base
#     for attr in ("minutos_por_unidad", "duracion_por_unidad_min", "minutos_por_habitacion"):
#         if hasattr(serv, attr):
#             per_unit = _safe_int(getattr(serv, attr)) or per_unit

#     if (base is not None) or (per_unit is not None):
#         return (base or 0) + (per_unit or 0)

#     return None


# def _parse_unidades_desde_desc(texto: Optional[str]) -> Optional[int]:
#     if not texto:
#         return None
#     m = re.search(r"(\d+)\s*(hab(itaci(o|ó)n(es)?)?|cuartos?|ba(ñ|n)os?|rooms?)", texto, re.I)
#     if m:
#         return _safe_int(m.group(1))
#     m = re.search(r"\b(\d+)\b", texto)
#     if m:
#         return _safe_int(m.group(1))
#     return None


# def _compute_duracion_total(
#     db: Session, empresa_id: UUID, detalles: List[DetalleOrdenServicioCreate], *, default_min: int = 120
# ) -> int:
#     total = 0
#     for d in detalles:
#         per_service_min = _lookup_servicio_duracion_min(db, empresa_id, d.servicio_id)
#         if not per_service_min:
#             base_min = 90
#             extra_por_unidad = 30
#             unidades = d.cantidad or _parse_unidades_desde_desc(d.descripcion) or 1
#             per_service_min = base_min + max(0, unidades - 1) * extra_por_unidad
#         unidades_desc = _parse_unidades_desde_desc(d.descripcion)
#         if d.cantidad and d.cantidad > 1 and not unidades_desc:
#             per_service_min = per_service_min * d.cantidad
#         total += per_service_min
#     return int(total) if total > 0 else default_min

# # ========================= Herramienta principal =========================


# class CreateOrdenTools:
#     def __init__(self, ctx: Dict[str, Any]):
#         self.ctx = ctx
#         self.log = ctx.get("logger")

#     # ---------------- Heurística local de “confirmación” ----------------
#     def _user_said_yes(self) -> bool:
#         """
#         Intenta detectar confirmación desde el contexto, para no quedar colgados
#         si el gating no inyecta confirmado=True.
#         """
#         try:
#             flags = set(self.ctx.get("flags") or [])
#             last_decision = (self.ctx.get("last_confirm_decision") or "").strip().lower()
#             if last_decision in {"yes", "y", "si", "sí"}:
#                 return True

#             txt = (self.ctx.get("last_user_text") or "").strip().lower()
#             if txt in {"si", "sí", "vale", "ok", "confirmo", "confirmar", "adelante", "de acuerdo"}:
#                 return True

#             intent = (self.ctx.get("last_user_intent") or "").strip().lower()
#             if intent in {"confirm", "accept", "yes"}:
#                 return True

#             if "pending_confirmation" in flags and "awaiting_user_input" in flags and txt:
#                 return True
#         except Exception:
#             pass
#         return False
#     # --------------------------------------------------------------------

#     def _create_orden(self, **kw) -> Dict[str, Any]:
#         db: Session = self.ctx["db"]

#         # tolera la forma {"kwargs": {...}}
#         if "kwargs" in kw and isinstance(kw["kwargs"], dict):
#             kw = kw["kwargs"]

#         # NORMALIZACIÓN PREVIA (acepta formas blandas desde el LLM)
#         kw = _pre_normalize_incoming(kw, self.ctx)

#         empresa_id: UUID = self.ctx["empresa_id"]
#         user_id: Optional[UUID] = self.ctx.get("user_id")

#         # ------ Hidratación desde drafts/pending si faltan partes ------
#         refs: Dict[str, Any] = self.ctx.get("refs", {}) or {}
#         pending_info: Dict[str, Any] = refs.get("pending_info") or {}

#         if not kw.get("cliente") and refs.get("draft_cliente"):
#             kw["cliente"] = refs["draft_cliente"]
#         if not kw.get("direccion") and refs.get("draft_direccion"):
#             kw["direccion"] = refs["draft_direccion"]

#         # Servicios desde drafts o pending_info si no vinieron
#         if not kw.get("servicios"):
#             _norm: List[Dict[str, Any]] = []
#             draft_srv = (refs.get("draft_servicios") or []) or ((refs.get("draft_orden") or {}).get("servicios") or [])
#             if not draft_srv:
#                 pi_args = (pending_info.get("args") or {})
#                 if isinstance(pi_args.get("servicios"), list):
#                     draft_srv = pi_args["servicios"]
#                 elif isinstance(pi_args.get("orden"), dict):
#                     o = pi_args["orden"]
#                     if isinstance(o.get("servicios"), list):
#                         draft_srv = o["servicios"]
#                     elif "servicio" in o and o["servicio"] is not None:
#                         s = o["servicio"]
#                         draft_srv = s if isinstance(s, list) else [s]
#             for it in (draft_srv or []):
#                 d = it.model_dump() if hasattr(it, "model_dump") else (dict(it) if isinstance(it, dict) else {"servicio_id": it})
#                 sid = d.get("servicio_id") or d.get("nombre") or d.get("id") or d.get("servicio")
#                 if not sid:
#                     continue
#                 pu = (d.get("precio_unitario") if d.get("precio_unitario") is not None else (d.get("precio") or d.get("importe")))
#                 if isinstance(pu, str):
#                     pu = _coerce_amount(pu)
#                 tot = d.get("total") if d.get("total") is not None else (d.get("costo") or d.get("importe_total"))
#                 if isinstance(tot, str):
#                     tot = _coerce_amount(tot)
#                 _norm.append({
#                     "servicio_id": sid,
#                     "cantidad": d.get("cantidad") or d.get("habitaciones") or 1,
#                     "descripcion": d.get("descripcion"),
#                     "precio_unitario": pu,
#                     "total": tot,
#                 })
#             if _norm:
#                 kw["servicios"] = _norm

#         # Normaliza/limpia servicios si vinieron
#         if kw.get("servicios"):
#             norm_incoming: List[Dict[str, Any]] = []
#             for it in kw["servicios"]:
#                 d = it.model_dump() if hasattr(it, "model_dump") else dict(it)
#                 sid = d.get("servicio_id") or d.get("nombre") or d.get("id") or d.get("servicio")
#                 pu = (d.get("precio_unitario") if d.get("precio_unitario") is not None else (d.get("precio") or d.get("importe")))
#                 if isinstance(pu, str):
#                     pu = _coerce_amount(pu)
#                 tot = d.get("total") or d.get("costo") or d.get("importe_total")
#                 if isinstance(tot, str):
#                     tot = _coerce_amount(tot)
#                 norm_incoming.append(
#                     {
#                         "servicio_id": sid,
#                         "cantidad": d.get("cantidad") or d.get("habitaciones") or 1,
#                         "descripcion": d.get("descripcion"),
#                         "precio_unitario": pu,
#                         "total": tot,
#                     }
#                 )
#             kw["servicios"] = norm_incoming

#         # Orden por defecto desde draft si falta
#         if "orden" not in kw:
#             d_orden = refs.get("draft_orden") or {}
#             kw["orden"] = {
#                 "observaciones": d_orden.get("observaciones"),
#                 "fecha": d_orden.get("fecha"),
#                 "hora_inicio": d_orden.get("hora_inicio"),
#                 "zona": d_orden.get("zona") or d_orden.get("zona_nombre"),
#             }
#         else:
#             kw.setdefault("orden", {})

#         # === Confirmación: no dependas de CreateOrdenArgs aquí (puede faltar cliente/dirección) ===
#         has_services = bool(kw.get("servicios"))
#         is_confirmed = bool(kw.get("confirmado")) or (self._user_said_yes() and has_services)

#         # ===========================================================
#         # FASE PREVIA (no confirmada): asegurar cliente + dirección + fecha/hora/zona
#         # ===========================================================
#         if not is_confirmed:
#             ctx_email, ctx_tel = _ctx_email_phone(self.ctx)
#             c_in = _as_dict(kw.get("cliente") or {})
#             provided_cliente_id = c_in.get("id")

#             cliente: Optional[Cliente] = None
#             if provided_cliente_id:
#                 cliente = db.get(Cliente, _to_uuid(provided_cliente_id))
#                 if not cliente or cliente.empresa_id != empresa_id:
#                     return {"status": "error", "message": "Cliente indicado no existe o no pertenece a la empresa."}
#             else:
#                 clientes_opts = _candidate_clientes(
#                     db,
#                     empresa_id,
#                     self.ctx,
#                     nombre=c_in.get("nombre"),
#                     apellido_1=c_in.get("apellido_1"),
#                     email=(c_in.get("email") or ctx_email),
#                     telefono=(c_in.get("telefono") or ctx_tel),
#                     user_id=self.ctx.get("user_id"),
#                 )
#                 if len(clientes_opts) == 1:
#                     cliente = db.get(Cliente, UUID(clientes_opts[0]["id"]))
#                 elif len(clientes_opts) > 1:
#                     return {
#                         "status": "need_more_data",
#                         "ask_spec": [
#                             {
#                                 "field": "cliente.id",
#                                 "label": "Selecciona el cliente",
#                                 "ask": "¿Qué cuenta de facturación quieres usar?",
#                                 "format": "uuid",
#                                 "options": clientes_opts,
#                             }
#                         ],
#                         "message": "He encontrado varias cuentas de facturación que podrían encajar. Elige uno.",
#                     }
#                 else:
#                     missing_min = []
#                     if not c_in.get("nombre"):
#                         missing_min.append("cliente.nombre")
#                     if not (c_in.get("email") or ctx_email):
#                         missing_min.append("cliente.email")
#                     if missing_min:
#                         return {
#                             "status": "need_more_data",
#                             "missing": missing_min,
#                             "message": "Faltan datos mínimos de la cuenta (nombre y email) o elige una cuenta existente.",
#                         }

#             # Determina cliente_id para dir
#             cliente_id_for_address = (
#                 str(getattr(cliente, "id", "") or provided_cliente_id or "").strip()
#             )

#             # Dirección
#             d_in = _as_dict(kw.get("direccion") or {})
#             provided_direccion_id = d_in.get("id")
#             direccion: Optional[DireccionCliente] = None

#             if provided_direccion_id:
#                 direccion = db.get(DireccionCliente, _to_uuid(provided_direccion_id))
#                 if (
#                     not direccion
#                     or direccion.empresa_id != empresa_id
#                     or (cliente and direccion.cliente_id != cliente.id)
#                 ):
#                     return {"status": "error", "message": "La dirección indicada no existe o no pertenece al cliente."}
#             else:
#                 if cliente_id_for_address and _is_uuid_like(cliente_id_for_address):
#                     dir_opts = _candidate_direcciones(db, empresa_id, UUID(cliente_id_for_address))
#                     if len(dir_opts) == 1:
#                         direccion = db.get(DireccionCliente, UUID(dir_opts[0]["id"]))
#                     elif len(dir_opts) > 1:
#                         return {
#                             "status": "need_more_data",
#                             "ask_spec": [
#                                 {
#                                     "field": "direccion.id",
#                                     "label": "Selecciona la dirección",
#                                     "ask": "¿Qué dirección quieres usar?",
#                                     "format": "uuid",
#                                     "options": dir_opts,
#                                 }
#                             ],
#                             "message": "Elige una dirección.",
#                         }
#                     else:
#                         # pedir mínimos para crear
#                         missing_dir = []
#                         if not d_in.get("calle"):
#                             missing_dir.append("direccion.calle")
#                         if d_in.get("numero_calle") in (None, ""):
#                             missing_dir.append("direccion.numero_calle")
#                         if not d_in.get("poblacion"):
#                             missing_dir.append("direccion.poblacion")
#                         if not d_in.get("provincia"):
#                             missing_dir.append("direccion.provincia")
#                         if missing_dir:
#                             return {
#                                 "status": "need_more_data",
#                                 "missing": missing_dir,
#                                 "message": "Faltan datos mínimos de la dirección o elige una existente.",
#                             }

#             # Fecha/hora programadas obligatorias
#             d_orden_any = _as_dict(refs.get("draft_orden") or {})
#             raw_orden = _as_dict(kw.get("orden") or {})
#             _fecha_in = raw_orden.get("fecha") or d_orden_any.get("fecha")
#             _hora_in = raw_orden.get("hora_inicio") or raw_orden.get("hora") or d_orden_any.get("hora_inicio") or d_orden_any.get("hora")
#             fecha_prog = _coerce_date(_fecha_in)
#             hora_prog = _coerce_time(_hora_in)
#             # Reunir faltantes a la vez (fecha, hora y servicios)
#             missing_fields = []
#             if not fecha_prog:
#                 missing_fields.append("orden.fecha")
#             if not hora_prog:
#                 missing_fields.append("orden.hora_inicio")

#             service_options = []
#             if not has_services:
#                 rows = (
#                     db.query(Servicio.nombre)
#                     .filter(Servicio.empresa_id == empresa_id, Servicio.activo == True)
#                     .order_by(Servicio.nombre.asc())
#                     .limit(20)
#                     .all()
#                 )
#                 service_options = [r[0] for r in rows]
#                 missing_fields.append("orden.servicios")

#             if missing_fields:
#                 # Mensaje compacto según lo que falte
#                 msg_parts = []
#                 if "orden.fecha" in missing_fields or "orden.hora_inicio" in missing_fields:
#                     msg_parts.append("la fecha y la hora de inicio")
#                 if "orden.servicios" in missing_fields:
#                     msg_parts.append("al menos un servicio (id o nombre) y su precio/cantidad")
#                 return {
#                     "status": "need_more_data",
#                     "missing": missing_fields,
#                     "message": "Faltan: " + " y ".join(msg_parts) + ".",
#                     "options": service_options if "orden.servicios" in missing_fields else [],
#                 }


            
#             # Preview para confirmación (no forzamos Pydantic aquí)
#             servicios_preview = [dict(s) for s in (kw.get("servicios") or [])]
#             return {
#                 "status": "require_confirmation",
#                 "message": "¿Confirmas crear la orden con el cliente y la dirección indicados?",
#                 "preview": {
#                     "cliente": c_in if c_in else ({"id": str(cliente.id)} if cliente else {}),
#                     "direccion": d_in if d_in else ({"id": str(direccion.id)} if direccion else {}),
#                     "orden": raw_orden,
#                     "servicios": servicios_preview,
#                 },
#             }

#         # ===========================================================
#         # PERSISTENCIA (confirmado=True)
#         # ===========================================================
#         if self.log:
#             self.log.info("orden_upsert_tool: PERSIST branch → resolviendo servicios")

#         # -------- SERVICIOS --------
#         # --- safety guard: si servicios está vacío pero vienen dentro de orden, normaliza aquí también ---
#         if not kw.get("servicios") and isinstance(kw.get("orden"), dict):
#             o = kw["orden"]
#             os = o.get("servicios") or o.get("servicio")
#             if os:
#                 tmp = os if isinstance(os, list) else [os]
#                 norm = []
#                 for it in tmp:
#                     if isinstance(it, str):
#                         norm.append({"servicio_id": it.strip(), "cantidad": 1})
#                     elif isinstance(it, dict):
#                         sid = it.get("servicio_id") or it.get("id") or it.get("servicio") or it.get("nombre")
#                         norm.append({
#                             "servicio_id": sid,
#                             "cantidad": int(it.get("cantidad") or it.get("habitaciones") or 1),
#                             "descripcion": it.get("descripcion"),
#                             "precio_unitario": (
#                                 it.get("precio_unitario")
#                                 if it.get("precio_unitario") is not None
#                                 else (it.get("precio") or it.get("importe"))
#                             ),
#                             "total": it.get("total") or it.get("costo") or it.get("importe_total"),
#                         })
#                 if norm:
#                     kw["servicios"] = norm

#         raw_servicios = [dict(s) for s in (kw.get("servicios") or [])]
#         resolved = _resolve_servicios_to_detalles(db, empresa_id, raw_servicios)
#         if not resolved.get("ok"):
#             if self.log:
#                 self.log.warning("orden_upsert_tool: servicios sin resolver -> %s", resolved)
#             return {
#                 "status": resolved.get("status", "need_more_data"),
#                 "missing": resolved.get("missing", []),
#                 "message": resolved.get("message"),
#                 "options": resolved.get("options", []),
#             }
#         detalles: List[DetalleOrdenServicioCreate] = resolved["detalles"]

#         if not detalles:
#             return {
#                 "status": "need_more_data",
#                 "missing": ["orden.servicios"],
#                 "message": "Necesito al menos un servicio válido (id/nombre) y su precio_unitario (alias: precio/importe).",
#             }

#         # -------- CLIENTE --------
#         c_in = _as_dict(kw.get("cliente") or {})
#         provided_cliente_id = c_in.get("id")
#         ctx_email, ctx_tel = _ctx_email_phone(self.ctx)
#         effective_email = c_in.get("email") or ctx_email
#         effective_tel = c_in.get("telefono") or ctx_tel

#         cliente: Optional[Cliente] = None
#         if provided_cliente_id:
#             cliente = db.get(Cliente, _to_uuid(provided_cliente_id))
#             if not cliente or cliente.empresa_id != empresa_id:
#                 return {"status": "error", "message": "Cliente indicado no existe o no pertenece a la empresa."}
#         else:
#             cliente = _find_existing_cliente(
#                 db,
#                 empresa_id,
#                 tipo_documento=c_in.get("tipo_documento"),
#                 numero_documento=c_in.get("numero_documento"),
#                 email=effective_email,
#                 telefono=effective_tel,
#                 nombre=c_in.get("nombre"),
#                 apellido_1=c_in.get("apellido_1"),
#                 log=self.log,
#             )

#         if not cliente:
#             missing_min = []
#             if not c_in.get("nombre"):
#                 missing_min.append("cliente.nombre")
#             if not effective_email:
#                 missing_min.append("cliente.email")
#             if missing_min:
#                 return {
#                     "status": "need_more_data",
#                     "missing": missing_min,
#                     "message": "Faltan datos mínimos del cliente (nombre y email) para crear.",
#                 }
#             cli_payload = {
#                 "nombre": c_in.get("nombre"),
#                 "apellido_1": c_in.get("apellido_1"),
#                 "apellido_2": c_in.get("apellido_2"),
#                 "email": effective_email,
#                 "telefono": effective_tel,
#                 "tipo_documento": c_in.get("tipo_documento"),
#                 "numero_documento": c_in.get("numero_documento"),
#                 "nacionalidad": c_in.get("nacionalidad"),
#                 "tipo_cliente": c_in.get("tipo_cliente") or c_in.get("tipo") or "persona",
#                 "sexo": c_in.get("sexo"),
#                 "fecha_nacimiento": c_in.get("fecha_nacimiento"),
#             }
#             try:
#                 cliente = crud_cliente.create(db, cliente_in=ClienteConContactoCreate(**cli_payload), empresa_id=empresa_id)
#             except IntegrityError:
#                 db.rollback()
#                 cliente = _find_existing_cliente(
#                     db,
#                     empresa_id,
#                     tipo_documento=c_in.get("tipo_documento"),
#                     numero_documento=c_in.get("numero_documento"),
#                     email=effective_email,
#                     telefono=effective_tel,
#                     nombre=c_in.get("nombre"),
#                     apellido_1=c_in.get("apellido_1"),
#                     log=self.log,
#                 )
#                 if not cliente:
#                     return {"status": "error", "message": "No pude crear ni reutilizar el cliente."}

#         # Vincular contacto ↔ user
#         try:
#             if self.ctx.get("user_id"):
#                 existentes = crud_contacto.get_contactos_by_user(db, user_id=self.ctx["user_id"]) or []
#                 if not any(str(ctt.cliente_id) == str(cliente.id) for ctt in existentes):
#                     contacto_in = ContactoCreate(
#                         cliente_id=cliente.id,
#                         user_id=self.ctx["user_id"],
#                         rol="principal",
#                         principal=True,
#                         email=effective_email or c_in.get("email"),
#                         telefono=effective_tel or c_in.get("telefono"),
#                     )
#                     crud_contacto.create_contacto(db, contacto_in=contacto_in)
#         except Exception:
#             try:
#                 db.rollback()
#             except Exception:
#                 pass

#         # -------- DIRECCIÓN --------
#         d_in = _as_dict(kw.get("direccion") or {})
#         provided_direccion_id = d_in.get("id")
#         direccion: Optional[DireccionCliente] = None

#         if provided_direccion_id:
#             direccion = db.get(DireccionCliente, _to_uuid(provided_direccion_id))
#             if not direccion or direccion.empresa_id != empresa_id or direccion.cliente_id != cliente.id:
#                 return {"status": "error", "message": "La dirección indicada no existe o no pertenece al cliente."}
#         else:
#             etiqueta_dir = (d_in.get("etiqueta") or "") or ((d_in.get("calle") or "") + (f", {d_in.get('numero_calle')}" if d_in.get("numero_calle") not in (None, "") else ""))
#             direccion = _find_existing_direccion(
#                 db,
#                 cliente_id=cliente.id,
#                 empresa_id=empresa_id,
#                 etiqueta=etiqueta_dir,
#                 calle=d_in.get("calle"),
#                 numero_calle=d_in.get("numero_calle"),
#                 poblacion=d_in.get("poblacion"),
#                 provincia=d_in.get("provincia"),
#                 codigo_postal=d_in.get("codigo_postal"),
#             )
#             if not direccion:
#                 missing_dir = []
#                 if not d_in.get("calle"):
#                     missing_dir.append("direccion.calle")
#                 if d_in.get("numero_calle") in (None, ""):
#                     missing_dir.append("direccion.numero_calle")
#                 if not d_in.get("poblacion"):
#                     missing_dir.append("direccion.poblacion")
#                 if not d_in.get("provincia"):
#                     missing_dir.append("direccion.provincia")
#                 if missing_dir:
#                     return {
#                         "status": "need_more_data",
#                         "missing": missing_dir,
#                         "message": "Faltan datos mínimos de la dirección para crear.",
#                     }
#                 dir_in = DireccionClienteCreate(
#                     cliente_id=cliente.id,
#                     etiqueta=etiqueta_dir or None,
#                     calle=d_in.get("calle"),
#                     numero_calle=d_in.get("numero_calle"),
#                     referencia=d_in.get("referencia"),
#                     sector=d_in.get("sector"),
#                     poblacion=d_in.get("poblacion"),
#                     provincia=d_in.get("provincia"),
#                     codigo_postal=d_in.get("codigo_postal"),
#                     empresa_id=empresa_id,
#                 )
#                 try:
#                     direccion = crud_direccion_cliente.create(db, obj_in=dir_in, empresa_id=empresa_id)
#                 except IntegrityError:
#                     db.rollback()
#                     return {"status": "error", "message": "No pude crear la dirección (restricción/duplicado)."}

#         # -------- Fechas/Horas --------
#         tzname = self.ctx.get("timezone") or "UTC"
#         try:
#             tz = ZoneInfo(tzname)
#         except Exception:
#             tz = ZoneInfo("UTC")
#         now = datetime.now(tz)
#         fecha_orden = now.date()
#         hora_inicio_orden = now.time().replace(second=0, microsecond=0)

#         d_orden_any = _as_dict(refs.get("draft_orden") or {})
#         raw_orden = _as_dict(kw.get("orden") or {})
#         _fecha_in = raw_orden.get("fecha") or d_orden_any.get("fecha")
#         _hora_in = raw_orden.get("hora_inicio") or raw_orden.get("hora") or d_orden_any.get("hora_inicio") or d_orden_any.get("hora")
#         fecha_prog = _coerce_date(_fecha_in)
#         hora_prog = _coerce_time(_hora_in)
#         if not (fecha_prog and hora_prog):
#             return {
#                 "status": "need_more_data",
#                 "missing": (["orden.fecha"] if not fecha_prog else []) + (["orden.hora_inicio"] if not hora_prog else []),
#                 "message": "Necesito la fecha y hora de inicio programadas.",
#             }

#         # -------- Zona --------
#         zona_raw = (
#             raw_orden.get("zona")
#             or raw_orden.get("zona_id")
#             or raw_orden.get("zona_nombre")
#             or d_in.get("sector")
#             or d_in.get("poblacion")
#             or d_in.get("provincia")
#             or self.ctx.get("zona_id")
#             or self.ctx.get("zona_nombre")
#         )
#         zona_res = _resolve_zona_id(db, empresa_id, zona_raw)
#         if not zona_res.get("ok"):
#             first = (
#                 db.query(ZonaGeografica.id)
#                 .filter(ZonaGeografica.empresa_id == empresa_id)
#                 .order_by(ZonaGeografica.nombre.asc())
#                 .first()
#             )
#             if first:
#                 zona_id_orden = first[0]
#             else:
#                 return {
#                     "status": "need_more_data",
#                     "missing": [{"field": "orden.zona", "provided": str(zona_raw), "options": zona_res.get("options", [])}],
#                     "message": zona_res.get("message", "Falta zona para la orden/asignación."),
#                     "options": zona_res.get("options", []),
#                 }
#         else:
#             zona_id_orden = zona_res["id"]

#         # -------- Crear Orden --------
#         ord_in = OrdenServicioCreate(
#             cliente_id=cliente.id,
#             direccion_id=direccion.id,
#             fecha=fecha_orden,
#             hora_inicio=hora_inicio_orden,
#             zona_id=zona_id_orden,
#             observaciones=raw_orden.get("observaciones"),
#             detalles=detalles,
#         )
#         orden = crud_orden_servicio.create(
#             db=db,
#             obj_in=ord_in,
#             user_id=user_id or cliente.id,
#             empresa_id=empresa_id,
#         )

#         # Persistencia
#         try:
#             db.commit()
#         except Exception:
#             db.rollback()
#             return {"status": "error", "message": "Fallo al confirmar la transacción de la orden."}
#         try:
#             db.refresh(orden)
#         except Exception:
#             pass

#         try:
#             exists = (
#                 db.execute(
#                     select(func.count())
#                     .select_from(OrdenServicioModel)
#                     .where(OrdenServicioModel.id == orden.id)
#                 ).scalar()
#             )
#             if not exists:
#                 return {"status": "error", "message": "La orden no se ha persistido correctamente."}
#         except Exception:
#             pass

#         # -------- ServicioAsignado --------
#         asignacion_id = None
#         asignacion_echo = None
#         try:
#             existing = crud_servicio_asignado.get_by_orden(db, orden_id=orden.id)
#             if existing:
#                 asignacion_id = str(existing.id)
#             else:
#                 tipo_servicio_id = detalles[0].servicio_id
#                 duracion_total = _compute_duracion_total(
#                     db, empresa_id, detalles, default_min=int(self.ctx.get("duracion_total_default", 120))
#                 )
#                 asignacion_in = ServicioAsignadoCreate(
#                     zona_id=zona_id_orden,
#                     tipo_servicio_id=tipo_servicio_id,
#                     fecha=fecha_prog,
#                     hora_inicio=hora_prog,
#                     duracion_total=int(duracion_total),
#                     estado_validacion=EstadoValidacion.valido,
#                     estado_confirmacion="pendiente",
#                     orden_id=orden.id,
#                 )
#                 estado_val = crud_servicio_asignado.validar_asignacion(
#                     db=db, empresa_id=empresa_id, asignacion=asignacion_in
#                 )
#                 asignacion_final = asignacion_in.model_copy(update={"estado_validacion": estado_val})
#                 asignacion = crud_servicio_asignado.create(db=db, obj_in=asignacion_final, empresa_id=empresa_id)
#                 asignacion_id = str(asignacion.id)
#                 asignacion_echo = {
#                     "id": asignacion_id,
#                     "zona_id": str(zona_id_orden),
#                     "tipo_servicio_id": str(tipo_servicio_id),
#                     "fecha": str(fecha_prog),
#                     "hora_inicio": str(hora_prog),
#                     "duracion_total": int(duracion_total),
#                     "estado_validacion": estado_val.value if isinstance(estado_val, EstadoValidacion) else str(estado_val),
#                 }
#         except Exception:
#             try:
#                 db.rollback()
#             except Exception:
#                 pass

#         echo = {
#             "cliente": {
#                 "id": str(getattr(cliente, "id", "")),
#                 "nombre": c_in.get("nombre"),
#                 "apellido_1": c_in.get("apellido_1"),
#                 "apellido_2": c_in.get("apellido_2"),
#                 "email": effective_email or c_in.get("email"),
#                 "user_id": str(user_id or ""),
#             },
#             "direccion": {
#                 "id": str(getattr(direccion, "id", "")),
#                 "calle": d_in.get("calle"),
#                 "numero_calle": d_in.get("numero_calle"),
#                 "etiqueta": d_in.get("etiqueta"),
#             },
#             "orden": {
#                 "id": str(getattr(orden, "id", "")),
#                 "observaciones": raw_orden.get("observaciones"),
#                 "fecha": str(getattr(orden, "fecha", fecha_orden)),
#                 "hora_inicio": str(getattr(orden, "hora_inicio", hora_inicio_orden)),
#                 "zona_id": str(zona_id_orden),
#             },
#             "asignacion": asignacion_echo
#             or {
#                 "id": asignacion_id,
#                 "fecha": str(fecha_prog),
#                 "hora_inicio": str(hora_prog),
#                 "zona_id": str(zona_id_orden),
#             },
#             "servicios": [
#                 {
#                     "servicio_id": str(d.servicio_id),
#                     "cantidad": d.cantidad,
#                     "precio_unitario": d.precio_unitario,
#                     "total": d.total,
#                 }
#                 for d in detalles
#             ],
#         }

#         # Email de alta (best-effort)
#         try:
#             email_to = "jesusvelasquezg@icloud.com"
#             texto_servicio = (
#                 f"Orden {echo['orden']['id']} registrada para {echo['cliente'].get('nombre','')} "
#                 f"{echo['cliente'].get('apellido_1','')} {echo['cliente'].get('apellido_2') or ''}. "
#                 f"Programado: {echo['asignacion'].get('fecha','')} "
#                 f"{echo['asignacion'].get('hora_inicio','')}. "
#                 f"Dirección: {echo['direccion'].get('etiqueta') or ((echo['direccion'].get('calle') or '') + ' ' + str(echo['direccion'].get('numero_calle') or ''))}."
#             ).strip()
#             email_data = generate_new_service_email(email_to=email_to, texto_servicio=texto_servicio)
#             send_email(email_to=email_to, subject="Registro de solicitud de Servicio", html_content=email_data.html_content)
#         except Exception:
#             pass

#         return {
#             "status": "ok",
#             "cliente_id": str(cliente.id),
#             "contacto_id": "",
#             "direccion_id": str(direccion.id),
#             "orden_id": str(orden.id),
#             "asignacion_id": asignacion_id,
#             "echo": echo,
#         }

#     def as_tools(self) -> List[Any]:
#         return [
#             StructuredTool.from_function(
#                 name="orden_upsert_tool",
#                 description=(
#                     "Crea una orden completa (cliente → dirección → orden con servicios). "
#                     "Además crea la asignación programada (servicio_asignado) con la fecha/hora del usuario. "
#                     "Para persistir se requiere cliente, dirección y confirmado=True. "
#                     "En fase previa ofrece clientes/direcciones existentes para elegir. "
#                     "Usa SIEMPRE esta herramienta para una **nueva reserva** (NO uses update_orden_tool si no hay orden_id)."
#                 ),
#                 func=self._create_orden,
#                 args_schema=CreateOrdenArgs,  # Se usa solo para la interfaz del tool
#                 metadata={
#                     "allow": [
#                         ["draft_orden"],
                         
#                     ],
#                     "forbid": [["awaiting_user_input", "needs_confirmation"]],
#                     "policies": ["draft_orden"],           
#                     "level": 3,
#                     "priority": 1,
#                     "confirmation": True,
#                     "requires_refs": ["draft_orden"],  
                    
#                     "write": True,
#                     "dedupe": True,
#                     "needs_confirmation": False,
#                     "accepts_service_name": True,
#                     "example_confirm_revise": {
#                         "decision": "revise",
#                         "tool": "orden_upsert_tool",
#                         "args": {
#                             "cliente": {"nombre": "<nombre>", "email": "<email>"},
#                             "direccion": {"id": "<direccion_id|opcional>", "calle": "<calle>", "numero_calle": 12, "poblacion": "<ciudad>", "provincia": "<provincia>"},
#                             "orden": {"fecha": "2025-10-08", "hora_inicio": "09:00", "zona": "<zona|opcional>"},
#                             "servicios": [{"servicio_id": "Limpieza General Básica", "cantidad": 1, "precio_unitario": 2700}],
#                             "confirmado": False
#                         }
#                     },
#                     "returns": {
#                         "status": "ok|require_confirmation|need_more_data|error",
#                         "cliente_id": "UUID",
#                         "contacto_id": "UUID",
#                         "direccion_id": "UUID",
#                         "orden_id": "UUID",
#                         "asignacion_id": "UUID",
#                     },
#                 },
#             )
#         ]


# def build_tools(ctx: Dict[str, Any]) -> List[Any]:
#     return CreateOrdenTools(ctx).as_tools()
