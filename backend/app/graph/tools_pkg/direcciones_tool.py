# app/graph/tools/address_tools.py
from __future__ import annotations

from typing import Any, Dict, List, Optional
from uuid import UUID
from decimal import Decimal
import re

from pydantic import BaseModel, Field, ConfigDict
from langchain_core.tools import StructuredTool

from app.graph.tools_schemas.direcciones import (ListDireccionesArgs,
                                                 SelectDireccionArgs,
                                                 CreateDireccionArgs,
                                                 UpdateDireccionArgs
                                                 )

# Modelos (OK importar aquí)
from app.models import Contacto, Direccion
from app.models.cuota import CuotaComunidad, EstadoCuota
from app.schemas.direccion import (
    DireccionCreate,
    DireccionUpdate,
    DireccionRead,
)
from app.crud.cuota import crud_cuota
from app.graph.flags import VALID_FLAGS as f


 
# =========================
#        Tools
# =========================

class AddressTools:
    """
    Herramientas del dominio 'direcciones':
    - Lista direcciones de TODAS las cuentas vinculadas al usuario (vía Contacto).
    - Crea en la PRIMERA cuenta del usuario (prioriza principal) usando tu CRUD.
    - Actualiza y puede mover la dirección a otra cuenta del usuario.
    - El CRUD de direcciones hace commit internamente (según tu implementación actual).
    """

    def __init__(self, ctx: Dict[str, Any]):
        self.db = ctx["db"]
        self.user_id: Optional[UUID] = ctx.get("user_id")
        self.empresa_id: Optional[UUID] = ctx.get("empresa_id")
        self.session_id: str = str(ctx["session_id"])
        self.logger = ctx["logger"]

    # ---------- Import perezoso del CRUD para evitar el ciclo ----------
    def _crud(self):
        from app.crud.direccion import crud_direccion
        return crud_direccion

    # ---------- Helpers ----------

    def _get_cuenta_ids_for_user(self) -> List[UUID]:
        """Devuelve TODOS los cuenta_id asociados al user por Contacto."""
        if not self.user_id:
            return []
        rows = (
            self.db.query(Contacto.cuenta_id)
            .filter(Contacto.user_id == self.user_id)
            .all()
        )
        return [r[0] for r in rows]  # [(cuenta_id,), ...] -> [cuenta_id, ...]

    def _get_first_cuenta_id_for_user(self) -> Optional[UUID]:
        """
        Devuelve la primera cuenta del usuario.
        Prioriza contacto principal si existe; si no, la primera por cuenta_id asc.
        """
        if not self.user_id:
            return None
        q = self.db.query(Contacto).filter(Contacto.user_id == self.user_id)
        if hasattr(Contacto, "principal"):
            q = q.order_by(Contacto.principal.desc(), Contacto.cuenta_id.asc())
        else:
            q = q.order_by(Contacto.cuenta_id.asc())
        cto = q.first()
        return cto.cuenta_id if cto else None

    def _direccion_belongs_to_user(self, direccion_id: UUID) -> Optional[Direccion]:
        """
        Dirección válida si pertenece a cualquiera de las cuentas del usuario
        y a la empresa actual.
        """
        if not self.empresa_id or not self.user_id:
            return None
        cuenta_ids = self._get_cuenta_ids_for_user()
        if not cuenta_ids:
            return None
        return (
            self.db.query(Direccion)
            .filter(
                Direccion.id == direccion_id,
                Direccion.empresa_id == self.empresa_id,
                Direccion.cuenta_id.in_(cuenta_ids),
            )
            .first()
        )

    def _cuenta_belongs_to_user(self, cuenta_id: UUID) -> bool:
        """True si el cuenta_id está entre las cuentas del usuario."""
        return cuenta_id in set(self._get_cuenta_ids_for_user())

    def _to_read(self, d: Direccion) -> Dict[str, Any]:
        """Serializa usando tu esquema de lectura (Dirección → dict)."""
        return DireccionRead.model_validate(d).model_dump()

    def _norm(self, v) -> Optional[str]:
        """Normaliza strings: quita espacios y convierte vacío/None en None."""
        if v is None:
            return None
        s = str(v).strip()
        return s or None

    def _to_uuid_str(self, v: Any) -> Optional[str]:
        if v is None:
            return None
        try:
            return str(UUID(str(v)))
        except Exception:
            s = str(v).strip()
            return s if s else None

    def _canon_text(self, v: Any) -> str:
        s = str(v or "").strip().lower()
        s = re.sub(r"[^\w]+", " ", s, flags=re.UNICODE)
        s = re.sub(r"\s+", " ", s).strip()
        return s

    def _resolve_address_selector(self, selector: Any) -> Optional[str]:
        raw = str(selector or "").strip()
        if not raw:
            return None

        explicit_uuid = self._to_uuid_str(raw)
        if explicit_uuid:
            return explicit_uuid

        refs = self.ctx.get("refs") or {}
        address_ctx = refs.get("address_ctx") or {}
        entries = address_ctx.get("address_list") or []
        if not isinstance(entries, list) or not entries:
            return None

        m = re.match(r"^(?:direccion|dirección|opcion|opción|numero|número)?\s*([1-9]\d*)$", raw, re.IGNORECASE)
        if m:
            idx = int(m.group(1)) - 1
            if 0 <= idx < len(entries) and isinstance(entries[idx], dict):
                return self._to_uuid_str(entries[idx].get("id"))

        selector_canon = self._canon_text(raw)
        matches: List[str] = []
        for item in entries:
            if not isinstance(item, dict):
                continue
            item_id = self._to_uuid_str(item.get("id"))
            if not item_id:
                continue
            text = str(item.get("text") or "").strip()
            if not text:
                continue
            candidates = {self._canon_text(text)}
            if ":" in text:
                candidates.add(self._canon_text(text.split(":", 1)[0]))
            if selector_canon in candidates:
                matches.append(item_id)
        if len(matches) == 1:
            return matches[0]

        return None

    def _format_address_label(self, d) -> str:
        """
        Construye un texto legible tipo:
        '{etiqueta} en {calle}, {numero} — {referencia}, {CP} {ciudad} {provincia} {pais}'
        Solo muestra las partes existentes.
        """
        etiqueta   = self._norm(getattr(d, "etiqueta", None))
        calle      = self._norm(getattr(d, "calle", getattr(d, "direccion", None)))
        numero     = self._norm(getattr(d, "numero_calle", None))
        unidad     = self._norm(getattr(d, "unidad", None))
        nombre_edificio = self._norm(getattr(d, "nombre_edificio", None))
        referencia = self._norm(getattr(d, "referencia", None))
        cp         = self._norm(getattr(d, "codigo_postal", None))
        ciudad     = self._norm(getattr(d, "ciudad", None))
        provincia  = self._norm(getattr(d, "provincia", None))
        sector  =    self._norm(getattr(d, "sector", None))
        pais       = self._norm(getattr(d, "pais", None))

        # Parte de vía: "Calle, 12" (si hay número) o solo "Calle"
        via_parts = []
        if calle:
            via_parts.append(calle)
            if numero:
                via_parts.append(numero)
            if referencia:
                via_parts.append("("+referencia+")")
            if nombre_edificio:
                via_parts.append(nombre_edificio)
            if unidad:
                via_parts.append(unidad)
            
        if ciudad:
            via_parts.append(ciudad)
        if provincia:
            via_parts.append(provincia)
        via_txt = ", ".join(via_parts) if via_parts else None

        # Base: "{etiqueta} en {vía}" | "{etiqueta}" | "{vía}" | "(sin dirección)"
        if etiqueta and via_txt:
            base = f"{etiqueta}:{via_txt}"
        elif etiqueta:
            base = etiqueta
        elif via_txt:
            base = via_txt
        else:
            base = "(sin dirección)"

        # Detalles: referencia y localización
        details = []
        if referencia:
            details.append(referencia)

        loc_parts = [p for p in [cp, ciudad, provincia, pais] if p]
        if loc_parts:
            # Junta CP + ciudad + provincia + país en una sola pieza
            details.append(" ".join(loc_parts))

        # Une base con detalles usando " — " y comas internas ya controladas
        if details:
            return f"{base} — {', '.join(details)}"
        return base

    def _build_estado_pago_cuotas(self, cuotas: List[CuotaComunidad]) -> Dict[str, Any]:
        """
        A partir de la lista de cuotas de una dirección, construye un resumen:

        - resumen: por cada estado (pendiente, impagada, pagada, anulada):
            - count
            - importe_total (suma de importes en ese estado)
        - pendiente_total: suma de importes en estado pendiente + impagada
        - detalle: lista de cuotas con año, mes, estado, importe y fechas.

        NOTA:
        - 'impagada' es lo que antes llamabas "vencida / no pagada".
        - 'pendiente_total' = pendiente + impagada.
        """
        # Inicializamos resumen con todos los estados conocidos
        resumen: Dict[str, Dict[str, Any]] = {
            e.value: {"count": 0, "importe_total": Decimal("0.00")}
            for e in EstadoCuota
        }

        detalle: List[Dict[str, Any]] = []
        pendiente_total = Decimal("0.00")

        for c in cuotas:
            # estado como string estable
            if isinstance(c.estado_pago, EstadoCuota):
                estado_key = c.estado_pago.value
            else:
                estado_key = str(c.estado_pago)

            # importe seguro como Decimal
            importe = Decimal(str(c.importe_total or "0.00"))

            # Acumular en resumen
            if estado_key not in resumen:
                resumen[estado_key] = {"count": 0, "importe_total": Decimal("0.00")}

            resumen[estado_key]["count"] += 1
            resumen[estado_key]["importe_total"] += importe

            # Para pendiente_total solo sumamos pendiente + impagada
            if c.estado_pago in (EstadoCuota.pendiente, EstadoCuota.impagada):
                pendiente_total += importe

            # Detalle por mes
            detalle.append(
                {
                    "anio": c.anio,
                    "mes": c.mes,
                    "estado": estado_key,
                    "importe_total": str(importe),
                    "fecha_vencimiento": c.fecha_vencimiento.isoformat()
                    if c.fecha_vencimiento
                    else None,
                    "fecha_pago": c.fecha_pago.isoformat() if c.fecha_pago else None,
                }
            )

        # Convertir importes de resumen a str para que todo sea JSON-friendly
        for est, data in resumen.items():
            if isinstance(data.get("importe_total"), Decimal):
                data["importe_total"] = str(data["importe_total"])

        return {
            "resumen": resumen,
            "pendiente_total": str(pendiente_total),
            "detalle": sorted(
                detalle, key=lambda x: (x["anio"], x["mes"])
            ),  # orden cronológico opcional
        }

    # ---------- Métodos negocio ----------

    def _list_addresses(self, **kw) -> Dict[str, Any]:
        ListDireccionesArgs(**kw)
        if not self.user_id:
            return {"status": "error", "kind": "address_list", "error_code": "user_id_missing", "error": "Falta user_id en el contexto"}
        if not self.empresa_id:
            return {"status": "error", "kind": "address_list", "error_code": "empresa_id_missing", "error": "Falta empresa_id en el contexto"}

        cuenta_ids = self._get_cuenta_ids_for_user()
        if not cuenta_ids:
            return {
                "status": "ok",
                "kind": "address_list",
                "address_ctx":{
                    "cuenta_ids": [],
                    "address_list": [],
                    "address_list_raw": [] },
            }

        direcciones = (
            self.db.query(Direccion)
            .filter(
                Direccion.empresa_id == self.empresa_id,
                Direccion.cuenta_id.in_(cuenta_ids),
            )
            .order_by(Direccion.id.desc())
            .all()
        )

        items = [{"id": str(d.id), "text": self._format_address_label(d)} for d in direcciones]

        # ===== cargar cuotas por dirección y construir estado_pago =====
        address_list_raw: List[Dict[str, Any]] = []
        if direcciones:
            # IDs de todas las direcciones
            dir_ids = [d.id for d in direcciones]

            # Cargamos cuotas agrupadas por direccion_id
            cuotas_por_dir = crud_cuota.get_by_direccion_ids(
                self.db,
                direccion_ids=dir_ids,
                empresa_id=self.empresa_id,
            )

            for d in direcciones:
                raw = self._to_read(d)  # dict base de DireccionRead
                cuotas = cuotas_por_dir.get(str(d.id), [])

                if cuotas:
                    # Añadimos estado_pago resumen + pendiente_total
                    raw["estado_pago"] = self._build_estado_pago_cuotas(cuotas)

                address_list_raw.append(raw)
        else:
            address_list_raw = []

        return {
            "status": "ok",
            "kind": "address_list",
            "address_ctx": {
                "accounts_list": [str(cid) for cid in cuenta_ids],
                "address_list": items,   
                "address_list_raw": address_list_raw,
            }                 
        }

    def _select_address(self, **kw) -> Dict[str, Any]:
        args = SelectDireccionArgs(**kw)
        if not self.user_id:
            return {"status": "error", "kind": "address_select", "error_code": "user_id_missing", "error": "Falta user_id en el contexto"}
        if not self.empresa_id:
            return {"status": "error", "kind": "address_select", "error_code": "empresa_id_missing", "error": "Falta empresa_id en el contexto"}

        resolved_id = self._resolve_address_selector(args.direccion_id)
        if not resolved_id:
            return {
                "status": "error",
                "kind": "address_select",
                "error_code": "address_not_found_or_forbidden",
                "error": "La dirección no pertenece al usuario o no existe",
            }

        direccion = self._direccion_belongs_to_user(UUID(resolved_id))
        if not direccion:
            return {"status": "error", "kind": "address_select", "error_code": "address_not_found_or_forbidden", "error": "La dirección no pertenece al usuario o no existe"}

        # Envelope estable (incluye always updated_fields vacío para simetría)
        return {
            "status": "ok",
            "kind": "address_select",
            "selected_ctx":{
                "selected_address_id": str(direccion.id),
             
            },
                "updated_fields": [],
            }

    def _create_address(self, **kw) -> Dict[str, Any]:
        args = CreateDireccionArgs(**kw)
        if not self.user_id:
            return {"status": "error", "kind": "address_create", "error_code": "user_id_missing", "error": "Falta user_id en el contexto"}
        if not self.empresa_id:
            return {"status": "error", "kind": "address_create", "error_code": "empresa_id_missing", "error": "Falta empresa_id en el contexto"}

        # Tomar la PRIMERA cuenta del usuario (cuenta_id no se expone en el schema)
        cuenta_id = self._get_first_cuenta_id_for_user()
        if not cuenta_id:
            return {"status": "error", "kind": "address_create", "error_code": "no_account_for_user", "error": "El usuario no tiene cuentas asociadas"}

        obj_in = DireccionCreate(
            cuenta_id=cuenta_id,
            etiqueta=args.etiqueta,
            descripcion=args.descripcion,
            calle=args.calle,
            numero_calle=args.numero_calle,
            unidad=args.unidad,
            nombre_edificio=args.nombre_edificio,
            referencia=args.referencia,
            sector=args.sector,
            poblacion=args.poblacion,
            provincia=args.provincia,
            codigo_postal=args.codigo_postal,
            zona_asignada=args.zona_asignada,
        )

        nueva = self._crud().create(self.db, obj_in=obj_in, empresa_id=self.empresa_id)

        return {
            "status": "ok",
            "kind": "address_create",
            "selected_ctx":{
                "selected_address_id": str(nueva.id),
            },
                "updated_fields": ["created"],
            }
    

    def _update_address(self, **kw) -> Dict[str, Any]:
        args = UpdateDireccionArgs(**kw)
        if not self.user_id:
            return {"status": "error", "kind": "address_update", "error_code": "user_id_missing", "error": "Falta user_id en el contexto"}
        if not self.empresa_id:
            return {"status": "error", "kind": "address_update", "error_code": "empresa_id_missing", "error": "Falta empresa_id en el contexto"}

        direccion = self._direccion_belongs_to_user(args.direccion_id)
        if not direccion:
            return {"status": "error", "kind": "address_update", "error_code": "address_not_found_or_forbidden", "error": "La dirección no pertenece al usuario o no existe"}

        # Calcular cambios antes de aplicar
        changes: List[str] = []
        # Cambio de cuenta (si se solicita)
        if args.new_cuenta_id is not None:
            if not self._cuenta_belongs_to_user(args.new_cuenta_id):
                return {"status": "error", "kind": "address_update", "error_code": "new_account_not_owned_by_user", "error": "La nueva cuenta no pertenece al usuario"}
            if args.new_cuenta_id != direccion.cuenta_id:
                changes.append("cuenta_id")
                direccion.cuenta_id = args.new_cuenta_id  # mover

        # Payload parcial de campos editables
        upd = DireccionUpdate(
            etiqueta=args.etiqueta,
            descripcion=args.descripcion,
            calle=args.calle,
            numero_calle=args.numero_calle,
            unidad=args.unidad,
            nombre_edificio=args.nombre_edificio,
            referencia=args.referencia,
            sector=args.sector,
            poblacion=args.poblacion,
            provincia=args.provincia,
            codigo_postal=args.codigo_postal,
            zona_asignada=args.zona_asignada,
        )

        # Calcular diferencias campo a campo
        for k, v in upd.model_dump(exclude_none=True).items():
            if getattr(direccion, k) != v:
                changes.append(k)

        # Ejecutar update vía CRUD (commit/refresh)
        updated = self._crud().update(self.db, db_obj=direccion, obj_in=upd)

        # Si no hubo cambios reales, puedes devolver already_current; mantenemos "ok" para simplificar
        return {
            "status": "ok",
            "kind": "address_update",
            "selected_ctx":{
                "selected_address_id": str(updated.id),
            },
            "updated_fields": changes,
            
        }

    # ---------- Exportación como tools ----------

    def as_tools(self) -> List[Any]:
       # list_tool = StructuredTool.from_function(
        #     name="tool_list_user_addresses",
        #     description=(
        #         "ENTITY=dirección. Obtiene las direcciones registradas para el usuario actual. "
        #         "Usar sólo por demanda explícita de la cuenta (cuando pida ver o revisar sus direcciones). "
        #         "No crea ni modifica direcciones."
        #     ),
        #     func=self._list_addresses,
        #     args_schema=ListDireccionesArgs,
        #     tags=["address", "read"],
        #     metadata={
        #         "version": "v1",
        #         "domain": "address",
        #         "dedupe": {
        #             "enabled": True,
        #             "strategy": "address_list_v1",
        #             "scope": "user",
        #             "cooldown_seconds": 60,
        #             "success_statuses": ["ok"],
        #         },
        #         "allow": [["required_by_user"], [f.USR_HAS_DATA_CONTACT]],
        #         "forbid": [[f.USR_WITHOUT_DATA_CONTACT]],
        #         "policy": [[f.ADDR_NOT_SELECTED]],
        #         "level": 1,
        #         "priority": 0,
        #         "confirmation": "Runtime",
        #         "allowed_procedures": ["seleccionar:direccion", "crear:orden", "actualizar:orden"],
        #     },
        # )

        select_tool = StructuredTool.from_function(
            name="seleccionar_direccion_tool",
            description=(
                "Selecciona una dirección ya registrada del usuario para usarla en servicios "
                "(por ejemplo, contratación o cambios de una orden). "
                "Acepta como selector el UUID, el número de la lista mostrada o el texto visible de la dirección "
                "en llm_ctx.views.address.address_list, y devuelve la dirección elegida. "
                "No crea ni modifica direcciones; no crees una nueva si ya existe "
                "una dirección adecuada."
            ),
            func=self._select_address,
            args_schema=SelectDireccionArgs,
            tags=["address", "read"],
            metadata={
                "version": "v1",
                "domain": "address",
                "dedupe": {
                    "enabled": True,
                    "strategy": "address_select_v1",
                    "scope": "session",
                    "cooldown_seconds": 0,
                    "success_statuses": ["ok"],
                },
                "allow": [[f.USR_HAS_DATA_CONTACT.value, f.ADDR_HAS_ANY.value]],
                "forbid": [[f.USR_WITHOUT_DATA_CONTACT.value], [f.ADDR_NOT_ANY.value]],
                "policy": [],
                "level": 1,
                "priority": 1,
                "write": True,
                "confirmation": "None",
                "intent_object": "seleccionar:direccion",
                "allowed_procedures": ["seleccionar:direccion", "crear:orden:address", "actualizar:orden:address"],
                "final_flags":f.ADDR_HAS_SELECTED.value
            },
        )

        create_tool = StructuredTool.from_function(
            name="crear_direccion_tool",
            description=(
                "Crea una nueva dirección de servicio para el usuario. "
                "Úsala SOLO si el usuario pide explícitamente crear una nueva dirección o si no hay ninguna "
                "dirección registrada adecuada. Es un dato de soporte necesario para algunos servicios, "
                "pero no crea órdenes ni completa por sí misma la contratación."
            ),
            func=self._create_address,
            args_schema=CreateDireccionArgs,
            tags=["address", "write"],
            metadata={
                "version": "v1",
                "write": True,
                "domain": "address",
                "dedupe": {"enabled": False},
                "allow": [ ],
                "forbid": [ ],
                "level": 1,
                "priority": 2,
                "confirmation": "Runtime",
                "intent_object": "crear:direccion",
                "allowed_procedures": ["crear:direccion", "crear:orden:address", "actualizar:orden:address"],
                "final_flags":f.ADDR_HAS_SELECTED.value

            },
        )

        update_tool = StructuredTool.from_function(
            name="actualizar_direccion_tool",
            description=(
                "Actualiza los datos de una dirección previamente registrada del usuario. "
                "Debes pasar 'direccion_id' tomando el valor del campo id del elemento de "
                "llm_ctx.views.address.address_list que se haya seleccionado. "
                "No crea nuevas direcciones; solo modifica una existente. "
                "Esta tool no debe utilizarse cuando la cuenta quiera cambiar de dirección de servicio, sino para actualizar los datos de una dirección. "
            ),
            func=self._update_address,
            args_schema=UpdateDireccionArgs,
            tags=["address", "write"],
            metadata={
                "version": "v1",
                "domain": "address",
                "write": True,
                "auto_confirm": True,
                "dedupe": {
                    "enabled": True,
                    "strategy": "address_update_v1",
                    "scope": "session",
                    "cooldown_seconds": 30,
                    "success_statuses": ["ok"],
                },
                "allow": [[f.USR_HAS_DATA_CONTACT.value, f.ADDR_HAS_ANY.value], [f.USR_HAS_DATA_CONTACT.value, f.ADDR_HAS_SELECTED.value]],
                "forbid": [],
                "level": 1,
                "priority": 2,
                "confirmation": "Runtime",
                "intent_object": "actualizar:direccion",
                "allowed_procedures": ["actualizar:direccion", "crear:orden:address", "actualizar:orden:address"],
                "final_flags":f.ADDR_HAS_SELECTED.value
            },
        )

        return [select_tool, create_tool, update_tool]


  

# Punto de entrada para autoload desde make_tools(...)
def build_tools(ctx: Dict[str, Any]) -> List[Any]:
    return AddressTools(ctx).as_tools()
