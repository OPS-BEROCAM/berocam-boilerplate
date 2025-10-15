# from __future__ import annotations
# from typing import Any, Dict, List, Optional, Tuple, Union
# from langchain_core.tools import StructuredTool
# from app.models.servicio import Servicio
# from app.graph.tools_schemas.drafts import ClienteDraft, DireccionDraft, OrdenDraft
# from pydantic import ValidationError
# from uuid import UUID
# from sqlalchemy.orm import Session
# from sqlalchemy import select, func
# import re 
# from datetime import datetime, date, time

# # Mapea cada draft_* al flag que habilita la siguiente etapa
# DRAFT_FLAG_MAP = {
#     "draft_cliente":   "client_available",
#     "draft_direccion": "address_available",
#     "draft_orden":     "order_available",
# }

# def _absorb_drafts_and_flags(payload: Dict[str, Any], flags: List[str], refs: Dict[str, Any]) -> tuple[list[str], dict]:
#     """Si una tool devuelve draft_*, lo guardamos en refs y añadimos el flag adecuado.
#        También acepta 'selected_direccion_id' como atajo y 'set_flags' si viene.
#     """
#     if not isinstance(payload, dict):
#         return flags, refs

#     new_flags = list(flags)
#     new_refs  = dict(refs)

#     # 1) Guardar cualquier draft_* y marcar su flag
#     for k, v in payload.items():
#         if k.startswith("draft_") and v is not None:
#             new_refs[k] = v
#             maybe_flag = DRAFT_FLAG_MAP.get(k)
#             if maybe_flag and maybe_flag not in new_flags:
#                 new_flags.append(maybe_flag)

#     # 2) Atajo: si la tool devuelve selected_direccion_id / direccion_id, compón un draft_direccion mínimo
#     sid = payload.get("selected_direccion_id") or payload.get("direccion_id")
#     if sid and "draft_direccion" not in new_refs:
#         new_refs["draft_direccion"] = {"id": str(sid)}
#         if "address_available" not in new_flags:
#             new_flags.append("address_available")

#     # 3) Si la tool trae set_flags explícitos, respétalos
#     for f in payload.get("set_flags", []) or []:
#         if isinstance(f, str) and f not in new_flags:
#             new_flags.append(f)

#     return new_flags, new_refs


# def _parse_date_like(v) -> Optional[date]:
#         if isinstance(v, date):
#             return v
#         if isinstance(v, str) and v.strip():
#             s = v.strip()
#             for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
#                 try:
#                     return datetime.strptime(s, fmt).date()
#                 except Exception:
#                     pass
#         return None

# def _parse_time_like(v) -> Optional[time]:
#     if isinstance(v, time):
#         return v
#     if isinstance(v, str) and v.strip():
#         s = v.strip()
#         for fmt in ("%H:%M", "%H:%M:%S"):
#             try:
#                 t = datetime.strptime(s, fmt).time()
#                 return t.replace(microsecond=0)
#             except Exception:
#                 pass
#     return None
    
# class UpsertDraftsTools:
#     def __init__(self, ctx: Dict[str, Any]):
#         self.ctx = ctx

#     # --- helper: nombre/uuid -> UUID -------------------------------------------------
#     def _resolve_servicio_id(
#         self, db: Session, empresa_id, value: Union[str, UUID]
#     ) -> Tuple[Optional[UUID], List[str]]:
#         # Si ya es UUID, úsalo
#         if isinstance(value, UUID):
#             return value, []
#         if isinstance(value, str):
#             s = value.strip()
#             # 1) ¿Es un UUID válido pasado como string?
#             try:
#                 return UUID(s), []
#             except Exception:
#                 pass
#             # 2) Búsqueda exacta case-insensitive por NOMBRE
#             row = db.execute(
#                 select(Servicio.id).where(
#                     Servicio.empresa_id == empresa_id,
#                     Servicio.activo == True,  # SQL Server: "= 1"
#                     func.lower(Servicio.nombre) == func.lower(s),
#                 )
#             ).first()
#             if row:
#                 return row[0], []

#             # 3) Fallback: contains (para nombres casi exactos)
#             rows = db.execute(
#                 select(Servicio.nombre, Servicio.id).where(
#                     Servicio.empresa_id == empresa_id,
#                     Servicio.activo == True,
#                     Servicio.nombre.ilike(f"%{s}%"),
#                 ).limit(5)
#             ).all()
#             if len(rows) == 1:
#                 return rows[0][1], []
#             return None, [r[0] for r in rows]
#         return None, []

#     def _resolve_servicio_id_from_candidates(
#         self, db: Session, empresa_id, candidates: List[str | UUID]
#     ) -> Tuple[Optional[UUID], List[str]]:
#         """Prueba varios candidatos (uuid o nombre) hasta resolver."""
#         for c in candidates:
#             if c is None:
#                 continue
#             sid, suggestions = self._resolve_servicio_id(db, empresa_id, c)
#             if sid:
#                 return sid, []
#         # Si ninguno resolvió, devuelve sugerencias por el último intento con nombre
#         sugg: List[str] = []
#         for c in candidates:
#             if isinstance(c, str):
#                 _, s = self._resolve_servicio_id(db, empresa_id, c)
#                 if s:
#                     sugg.extend(s)
#         # dedup
#         sugg = list(dict.fromkeys(sugg))
#         return None, sugg

#     def _upsert_cliente(self, **kwargs) -> Dict[str, Any]:
#         try:
#             model = ClienteDraft(**kwargs)
#         except ValidationError as e:
#             return {
#                 "status": "need_more_data",
#                 "missing": [er["loc"][0] for er in e.errors() if er.get("loc")],
#                 "message": "Necesito el nombre y al menos un medio de contacto (teléfono o email).",
#                 "raw": e.errors(),
#             }
#         return {"status": "ok", "draft_cliente": model.model_dump(), "set_flags": ["client_available"]}

#     def _upsert_direccion(self, **kwargs) -> Dict[str, Any]:
#         try:
#             model = DireccionDraft(**kwargs)
#         except ValidationError as e:
#             return {
#                 "status": "need_more_data",
#                 "missing": [er["loc"][0] for er in e.errors() if er.get("loc")],
#                 "message": "Para la dirección necesito calle, número, ciudad y provincia. Si hay torre/apto, indícalos también.",
#                 "raw": e.errors(),
#             }

#         required = ["calle", "numero_calle", "poblacion", "provincia"]
#         missing = [k for k in required if getattr(model, k, None) in (None, "", [])]

#         if missing:
#             return {
#                 "status": "need_more_data",
#                 "missing": missing,
#                 "message": "Para la dirección necesito calle, número, ciudad y provincia. ¿Me los compartes?",
#             }

#         return {"status": "ok", "draft_direccion": model.model_dump(), "set_flags": ["address_available"]}

    
#     def _upsert_orden(self, **kwargs) -> Dict[str, Any]:
#         """
#         Normaliza servicios: si llega nombre en `servicio_id` o si la descripción
#         contiene el nombre de catálogo (p.ej. 'Servicio de Limpieza General Básica'),
#         se resuelve a UUID. Si no se puede resolver, devolvemos need_more_data con sugerencias.
#         """
#         db: Session = self.ctx["db"]
#         empresa_id = self.ctx["empresa_id"]
        
#         # Hotfix: a veces el LLM manda todo bajo 'kwargs'
#         if "kwargs" in kwargs and isinstance(kwargs["kwargs"], dict):
#             kwargs = kwargs["kwargs"]
            
#         # === aplanar variantes comunes del LLM ================================
#         # 1) Soporte para 'orden.servicio' -> 'servicios=[...]'
#         if "orden" in kwargs and isinstance(kwargs["orden"], dict):
#             o = kwargs.pop("orden")
#             if "servicio" in o and "servicios" not in kwargs:
#                 # acepta string o dict; tu normalizador ya convierte strings a dicts
#                 kwargs["servicios"] = [o["servicio"]]

#         # 2) Soporte para 'direccion': {'id': ...} -> 'direccion_id'
#         if "direccion_id" not in kwargs:
#             maybe_dir = kwargs.get("direccion")
#             if isinstance(maybe_dir, dict) and "id" in maybe_dir:
#                 kwargs["direccion_id"] = maybe_dir["id"]

#         # === PRE-NORMALIZACIÓN de servicios (evita que el gating falle por 'servicios.0') ===
#         try:
#             top_costo = kwargs.pop("costo", None)
            
#             sv = kwargs.get("servicios")
#             if isinstance(sv, list):
#                 norm_sv: List[Dict[str, Any]] = []
#                 for it in sv:
#                     if isinstance(it, str):
#                         # string → dict compatible con OrdenDraft
#                         norm_sv.append({"servicio_id": it})
#                     elif isinstance(it, dict):
#                         d = dict(it)
#                         if "servicio_id" not in d:
#                             nom = d.get("nombre") or d.get("name")
#                             if isinstance(nom, str) and nom.strip():
#                                 d["servicio_id"] = nom.strip()
                        
#                         if "precio_unitario" not in d:
#                             for alias in ("precio", "importe", "costo", "coste"):
#                                 if alias in d:
#                                     d["precio_unitario"] = d[alias]
#                                     break

#                         norm_sv.append(d)
#                     else:
#                         norm_sv.append(it)
                        
#                 # Si vino un costo global y hay un único servicio sin precio, úsalo
#                 if top_costo is not None and len(norm_sv) == 1 and "precio_unitario" not in norm_sv[0]:
#                     norm_sv[0]["precio_unitario"] = top_costo
                    
#                 kwargs = dict(kwargs)
#                 kwargs["servicios"] = norm_sv
#         except Exception:
#             pass
#         # =============================================================================

#         try:
#             args = OrdenDraft(**kwargs)  # ✅ parseo correcto tras normalización
#         except ValidationError as e:
#             return {
#                 "status": "need_more_data",
#                 "missing": [er["loc"][0] for er in e.errors() if er.get("loc")],
#                 "message": "La orden debe incluir al menos un servicio, además de fecha y hora de inicio.",
#                 "raw": e.errors(),
#             }

#         normalized = []
#         unresolved = []

#         for idx, item in enumerate(args.servicios or []):
#             # candidatos de búsqueda:
#             candidates: List[Union[str, UUID]] = []

#             # 1) lo que venga en servicio_id
#             if item.servicio_id is not None:
#                 candidates.append(item.servicio_id)
#             # 1.1) nombre explícito (si vino como string → tu validador lo metió aquí)
#             if getattr(item, "nombre", None):
#                 candidates.append(item.nombre)
            
#             # 2) la descripción completa (ej.: "Servicio de Limpieza General Básica para 3 habitaciones")
#             if item.descripcion:
#                 desc_full = item.descripcion.strip()
#                 candidates.append(desc_full)

#                 # 3) recortar "para ..." (nos quedamos con el "nombre catálogo")
#                 desc_base = re.split(r"\s+para\s+", desc_full, 1)[0]
#                 if desc_base != desc_full:
#                     candidates.append(desc_base)

#                 # 4) quitar prefijo "Servicio de "
#                 desc_no_prefix = re.sub(r"^\s*servicio\s+de\s+", "", desc_base, flags=re.I)
#                 if desc_no_prefix != desc_base:
#                     candidates.append(desc_no_prefix)

#             sid, suggestions = self._resolve_servicio_id_from_candidates(db, empresa_id, candidates)
#             if not sid:
#                 unresolved.append({
#                     "index": idx,
#                     "field": "servicio_id",
#                     "provided": str(item.servicio_id),
#                     "descripcion": item.descripcion,
#                     "suggestions": suggestions,
#                 })
#             else:
#                 normalized.append({
#                     "servicio_id": str(sid),
#                     "cantidad": item.cantidad,
#                     "descripcion": item.descripcion,
#                     "precio_unitario": item.precio_unitario,
#                     "total": item.total,
#                 })

#         if unresolved:
#             # devolver opciones con id+nombre (no solo nombres)
#             rows = db.execute(
#                 select(Servicio.id, Servicio.nombre).where(
#                     Servicio.empresa_id == empresa_id,
#                     Servicio.activo == True
#                 ).order_by(Servicio.nombre.asc()).limit(200)
#             ).all()

#             servicios_disponibles = [
#                 {"id": str(r[0]), "nombre": r[1]}
#                 for r in rows
#             ]

#             # intento de sugerencia exacta por nombre si vino en descripcion o provided
#             for item in unresolved:
#                 desc = (item.get("descripcion") or "").strip().lower()
#                 prov = (item.get("provided") or "").strip().lower()
#                 nombre = (item.get("nombre") or "").strip().lower() if "nombre" in item else ""
#                 match = next(
#                     (s for s in servicios_disponibles if s["nombre"].strip().lower() in {desc, prov, nombre}),
#                     None
#                 )
#                 if match:
#                     item["suggested_id"] = match["id"]

#             return {
#                 "status": "need_more_data",
#                 "message": "Falta el identificador del servicio. Indica `servicios[i].servicio_id` con uno de los IDs listados.",
#                 "missing": unresolved,
#                 "options": {"servicios_disponibles": servicios_disponibles},
#             }

#         fecha_norm = _parse_date_like(getattr(args, "fecha", None))
#         hora_norm  = _parse_time_like(getattr(args, "hora_inicio", None))

#         payload = {
#             "observaciones": args.observaciones,
#             "servicios": normalized,
#             "fecha": fecha_norm,
#             "hora_inicio": hora_norm,
#         }
#         # si te llegó la dirección, inclúyela para que el post_tools_update pueda marcar el flag
#         did = kwargs.get("direccion_id")
#         if did:
#             payload["direccion_id"] = str(did)
            
#         return {"status": "ok", "draft_orden": payload, "draft_servicios": normalized, "servicios": normalized, "set_flags": ["order_available"]}

#     def as_tools(self) -> List[Any]:
#         return [
#             StructuredTool.from_function(
#                 name="upsert_cliente_draft_tool",
#                 description="Valida y guarda en memoria los datos de la cuenta de facturación asociada especificado.",
#                 func=self._upsert_cliente,
#                 args_schema=ClienteDraft,
#                 metadata={
#                     "allow": [["with_user_contact","address_available"]],
#                     "forbid": [["client_available"]],
#                     "policies": [["with_user_contact","address_available","cllent_not_available"]],
#                     "level": 2,
#                     "priority": 0,
#                     "confirmation": True,
#                     "dedupe": True,
#                     "write": True,
#                     # hints de orquestación
#                     "set_flags_on_ok": ["client_available"],
#                     "writes_refs": ["draft_cliente"],
#                 },
#             ),
#             StructuredTool.from_function(
#                 name="upsert_direccion_draft_tool",
#                 description="Valida y guarda en memoria los datos de dirección. No persiste en BBDD. Marca address_available.",
#                 func=self._upsert_direccion,
#                 args_schema=DireccionDraft,
#                 metadata={
#                     "allow": [["with_user_contact"]],
#                     "forbid": [["address_available"]],
#                     "policies": [],
#                     "dedupe": True,
#                     "write": True,
#                      "level": 2,
#                      "priority": 0,
#                     "confirmation": True,
#                     # hints de orquestación
#                     "set_flags_on_ok": ["address_available"],
#                     "writes_refs": ["draft_direccion"],
#                 },
#             ),
#             StructuredTool.from_function(
#                 name="upsert_orden_draft_tool",
#                 description="Valida observaciones y servicios. No persiste en BBDD. Marca order_available cuando hay ≥1 servicio.",
#                 func=self._upsert_orden,
#                 args_schema=OrdenDraft,
#                 metadata={
#                     "allow": [["address_available", "client_available", "with_user_contact"],
#                               ["ADDR_HAS_SELECTED", "with_user_contact"]
#                               ], 
#                     "forbid": [["order_available"]],
#                     "policies": [],
#                     "confirmation": True,
#                     "level": 2,
#                     "priority": 0,
#                     "dedupe": True,
#                     "write": True,
#                     "set_flags_on_ok": ["order_available"],
#                     "writes_refs": ["draft_orden", "draft_servicios"],
#                 },
#             ),
#         ]


# def build_tools(ctx: Dict[str, Any]):
#     return UpsertDraftsTools(ctx).as_tools()
