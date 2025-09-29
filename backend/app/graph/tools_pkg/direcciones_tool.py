# app/graph/tools/address_tools.py
from __future__ import annotations

from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, Field, ConfigDict
from langchain_core.tools import StructuredTool

# Modelos (OK importar aquí)
from app.models import Contacto, DireccionCliente
from app.schemas.direccion_cliente import (
    DireccionClienteCreate,
    DireccionClienteUpdate,
    DireccionClienteRead,
)
from app.graph.flags import VALID_FLAGS as f


# =========================
#   Schemas de entrada (tools)
# =========================

class ListDireccionesArgs(BaseModel):
    """Lista las direcciones de TODOS los clientes asociados al usuario."""
    model_config = ConfigDict(extra="ignore")


class SelectDireccionArgs(BaseModel):
    """Selecciona (valida y devuelve) una dirección del usuario (cualquiera de sus clientes)."""
    direccion_id: UUID = Field(..., description="id del item cuyo text selecciona el usuario")


class CreateDireccionArgs(BaseModel):
    """Crea una dirección en el PRIMER cliente del usuario (prioriza principal si existe)."""
    etiqueta: Optional[str] = Field(None, max_length=120, description = "Contiene datos como la Torre y el Apartamento")
    calle: Optional[str] = Field(None, max_length=128)
    numero_calle: Optional[int] = None
    referencia: Optional[str] = Field(None, max_length=128, description ="Se usa para identificar la posición del edificio en la calle")
    sector: Optional[str] = Field(None, max_length=128)
    poblacion: Optional[str] = Field(None, max_length=128)
    provincia: Optional[str] = Field(None, max_length=128)
    codigo_postal: Optional[str] = Field(None, max_length=20)


class UpdateDireccionArgs(BaseModel):
    """Actualiza parcialmente una dirección; puede moverla a otro cliente del usuario."""
    direccion_id: UUID = Field (..., description="id del item cuyo text selecciona el usuario para actualizar")
    # nuevos datos de la dirección
    etiqueta: Optional[str] = Field(None, max_length=120)
    calle: Optional[str] = Field(None, max_length=128)
    numero_calle: Optional[int] = None
    referencia: Optional[str] = Field(None, max_length=128)
    sector: Optional[str] = Field(None, max_length=128)
    poblacion: Optional[str] = Field(None, max_length=128)
    provincia: Optional[str] = Field(None, max_length=128)
    codigo_postal: Optional[str] = Field(None, max_length=20)
    # mover a otro cliente del usuario
    new_cliente_id: Optional[UUID] = Field(
        None, description="Si se indica, la dirección pasará a este cliente (debe pertenecer al usuario)."
    )


# =========================
#        Tools
# =========================

class AddressTools:
    """
    Herramientas del dominio 'direcciones':
    - Lista direcciones de TODOS los clientes vinculados al usuario (vía Contacto).
    - Crea en el PRIMER cliente del usuario (prioriza principal) usando tu CRUD.
    - Actualiza y puede mover la dirección a otro cliente del usuario.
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
        from app.crud.direccion_cliente import crud_direccion_cliente
        return crud_direccion_cliente

    # ---------- Helpers ----------

    def _get_cliente_ids_for_user(self) -> List[UUID]:
        """Devuelve TODOS los cliente_id asociados al user por Contacto."""
        if not self.user_id:
            return []
        rows = (
            self.db.query(Contacto.cliente_id)
            .filter(Contacto.user_id == self.user_id)
            .all()
        )
        return [r[0] for r in rows]  # [(cliente_id,), ...] -> [cliente_id, ...]

    def _get_first_cliente_id_for_user(self) -> Optional[UUID]:
        """
        Devuelve el primer cliente del usuario.
        Prioriza contacto principal si existe; si no, el primero por cliente_id asc.
        """
        if not self.user_id:
            return None
        q = self.db.query(Contacto).filter(Contacto.user_id == self.user_id)
        if hasattr(Contacto, "principal"):
            q = q.order_by(Contacto.principal.desc(), Contacto.cliente_id.asc())
        else:
            q = q.order_by(Contacto.cliente_id.asc())
        cto = q.first()
        return cto.cliente_id if cto else None

    def _direccion_belongs_to_user(self, direccion_id: UUID) -> Optional[DireccionCliente]:
        """
        Dirección válida si pertenece a cualquiera de los clientes del usuario
        y a la empresa actual.
        """
        if not self.empresa_id or not self.user_id:
            return None
        cliente_ids = self._get_cliente_ids_for_user()
        if not cliente_ids:
            return None
        return (
            self.db.query(DireccionCliente)
            .filter(
                DireccionCliente.id == direccion_id,
                DireccionCliente.empresa_id == self.empresa_id,
                DireccionCliente.cliente_id.in_(cliente_ids),
            )
            .first()
        )

    def _cliente_belongs_to_user(self, cliente_id: UUID) -> bool:
        """True si el cliente_id está entre los clientes del usuario."""
        return cliente_id in set(self._get_cliente_ids_for_user())

    def _to_read(self, d: DireccionCliente) -> Dict[str, Any]:
        """Serializa usando tu esquema de lectura (Dirección → dict)."""
        return DireccionClienteRead.model_validate(d).model_dump()

    def _norm(self, v) -> Optional[str]:
        """Normaliza strings: quita espacios y convierte vacío/None en None."""
        if v is None:
            return None
        s = str(v).strip()
        return s or None

    def _format_address_label(self, d) -> str:
        """
        Construye un texto legible tipo:
        '{etiqueta} en {calle}, {numero} — {referencia}, {CP} {ciudad} {provincia} {pais}'
        Solo muestra las partes existentes.
        """
        etiqueta   = self._norm(getattr(d, "etiqueta", None))
        calle      = self._norm(getattr(d, "calle", getattr(d, "direccion", None)))
        numero     = self._norm(getattr(d, "numero_calle", None))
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



    # ---------- Métodos negocio ----------

    def _list_addresses(self, **kw) -> Dict[str, Any]:
        ListDireccionesArgs(**kw)
        if not self.user_id:
            return {"status": "error", "kind": "address_list", "error_code": "user_id_missing", "error": "Falta user_id en el contexto"}
        if not self.empresa_id:
            return {"status": "error", "kind": "address_list", "error_code": "empresa_id_missing", "error": "Falta empresa_id en el contexto"}

        cliente_ids = self._get_cliente_ids_for_user()
        if not cliente_ids:
            return {
                "status": "ok",
                "kind": "address_list",
                "address_ctx":{
                    "cliente_ids": [],
                    "address_list": [],
                    "address_list_raw": [] },
            }

        direcciones = (
            self.db.query(DireccionCliente)
            .filter(
                DireccionCliente.empresa_id == self.empresa_id,
                DireccionCliente.cliente_id.in_(cliente_ids),
            )
            .order_by(DireccionCliente.id.desc())
            .all()
        )

        items = [{"id": str(d.id), "text": self._format_address_label(d)} for d in direcciones]

        return {
            "status": "ok",
            "kind": "address_list",
            "address_ctx": {
                "clients_list": [str(cid) for cid in cliente_ids],
                "address_list": items,   
                "address_list_raw": [self._to_read(d) for d in direcciones]
            }                 
        }

    def _select_address(self, **kw) -> Dict[str, Any]:
        args = SelectDireccionArgs(**kw)
        if not self.user_id:
            return {"status": "error", "kind": "address_select", "error_code": "user_id_missing", "error": "Falta user_id en el contexto"}
        if not self.empresa_id:
            return {"status": "error", "kind": "address_select", "error_code": "empresa_id_missing", "error": "Falta empresa_id en el contexto"}

        direccion = self._direccion_belongs_to_user(args.direccion_id)
        if not direccion:
            return {"status": "error", "kind": "address_select", "error_code": "address_not_found_or_forbidden", "error": "La dirección no pertenece al usuario o no existe"}

        # Envelope estable (incluye always updated_fields vacío para simetría)
        return {
            "status": "ok",
            "kind": "address_select",
            "address_ctx":{
                "selected_address_id": str(direccion.id),
                "selected_client_id": str(direccion.cliente_id),
                "selected_address": self._to_read(direccion)
            
            },
                "updated_fields": [],
            }

    def _create_address(self, **kw) -> Dict[str, Any]:
        args = CreateDireccionArgs(**kw)
        if not self.user_id:
            return {"status": "error", "kind": "address_create", "error_code": "user_id_missing", "error": "Falta user_id en el contexto"}
        if not self.empresa_id:
            return {"status": "error", "kind": "address_create", "error_code": "empresa_id_missing", "error": "Falta empresa_id en el contexto"}

        # Tomar el PRIMER cliente del usuario
        cliente_id = self._get_first_cliente_id_for_user()
        if not cliente_id:
            return {"status": "error", "kind": "address_create", "error_code": "no_client_for_user", "error": "El usuario no tiene clientes asociados"}

        obj_in = DireccionClienteCreate(
            cliente_id=cliente_id,
            etiqueta=args.etiqueta,
            calle=args.calle,
            numero_calle=args.numero_calle,
            referencia=args.referencia,
            sector=args.sector,
            poblacion=args.poblacion,
            provincia=args.provincia,
            codigo_postal=args.codigo_postal,
        )

        nueva = self._crud().create(self.db, obj_in=obj_in, empresa_id=self.empresa_id)

        return {
            "status": "ok",
            "kind": "address_create",
            "address_ctx":{
                "selected_client_id": str(cliente_id),
                "selected_address_id": str(nueva.id),
                "selected_address": self._to_read(nueva)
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
        # Cambio de cliente (si se solicita)
        if args.new_cliente_id is not None:
            if not self._cliente_belongs_to_user(args.new_cliente_id):
                return {"status": "error", "kind": "address_update", "error_code": "new_client_not_owned_by_user", "error": "El nuevo cliente no pertenece al usuario"}
            if args.new_cliente_id != direccion.cliente_id:
                changes.append("cliente_id")
                direccion.cliente_id = args.new_cliente_id  # mover

        # Payload parcial de campos editables
        upd = DireccionClienteUpdate(
            etiqueta=args.etiqueta,
            calle=args.calle,
            numero_calle=args.numero_calle,
            referencia=args.referencia,
            sector=args.sector,
            poblacion=args.poblacion,
            provincia=args.provincia,
            codigo_postal=args.codigo_postal,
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
            "address_ctx":{
                "selected_address_id": str(updated.id),
                "selected_client_id": str(updated.cliente_id),
                "selected_address": self._to_read(updated)},
            "updated_fields": changes,
            
        }

    # ---------- Exportación como tools ----------

    def as_tools(self) -> List[Any]:
        list_tool = StructuredTool.from_function(
            name="tool_list_user_addresses",
            description="Obtiene las direcciones registradas para el usuario actual.",
            func=self._list_addresses,
            args_schema=ListDireccionesArgs,
            tags=["address", "read"],
            metadata={
                "version": "v1",
                "domain": "address",
                "dedupe": {
                    "enabled": True,
                    "strategy": "address_list_v1",
                    "scope": "user",
                    "cooldown_seconds": 60,
                    "success_statuses": ["ok"],
                },
                "allow": [["required_by_user"], [f.USR_HAS_DATA_CONTACT]],
                "forbid":[[f.USR_WITHOUT_DATA_CONTACT]],
                "policy":[[f.ADDR_NOT_SELECTED]]
            },
        )

        select_tool = StructuredTool.from_function(
            name="tool_select_address",
            description="Selecciona una dirección de la address_list del usuario para modificarla  o contratar servicios. Requiere el campo 'id' del la dirección a seleccionar.",
            func=self._select_address,
            args_schema=SelectDireccionArgs,
            tags=["address", "read"],
            metadata={
                "version": "v1",
                "write" : True,
                "domain": "address",
                "dedupe": {
                    "enabled": True,
                    "strategy": "address_select_v1",
                    "scope": "session",
                    "cooldown_seconds": 0,
                    "success_statuses": ["ok"],
                },
                "allow": [[f.USR_HAS_DATA_CONTACT,f.ADDR_NOT_SELECTED,], ["required_by_user"]],
                "forbid":[[f.USR_WITHOUT_DATA_CONTACT]],
                "policy":[[f.ADDR_NOT_SELECTED]],
                
            },
        )

        create_tool = StructuredTool.from_function(
            name="tool_create_address",
            description="Crea una nueva dirección y la asocia a la primera cuenta de facturación del usuario (prioriza principal si existe).",
            func=self._create_address,
            args_schema=CreateDireccionArgs,
            tags=["address", "write"],
            metadata={
                "version": "v1",
                "write": True,
                "domain": "address",
                "dedupe": {"enabled": False},
                "allow": [[f.USR_HAS_DATA_CONTACT,f.ADDR_NOT_SELECTED], ["required_by_user"]],
                "forbid":[[f.USR_WITHOUT_DATA_CONTACT]]
            },
        )

        update_tool = StructuredTool.from_function(
            name="tool_update_address",
            description="Actualiza parcialmente la dirección seleccionada selected_addres_id y puede moverla a otro cuenta de facturación del usuario. La dirección se identifica por su id",
            func=self._update_address,
            args_schema=UpdateDireccionArgs,
            tags=["address", "write"],
            metadata={
                "version": "v1",
                "domain": "address",
                "write": True,
                "dedupe": {
                    "enabled": True,
                    "strategy": "address_update_v1",
                    "scope": "session",
                    "cooldown_seconds": 30,
                    "success_statuses": ["ok"],
                },
                "allow": [[f.USR_HAS_DATA_CONTACT,f.ADDR_HAS_SELECTED], ["required_by_user"]],
                "forbid":[[f.USR_WITHOUT_DATA_CONTACT]]
            },
        )

        return [list_tool, select_tool, create_tool, update_tool]


# Punto de entrada para autoload desde make_tools(...)
def build_tools(ctx: Dict[str, Any]) -> List[Any]:
    return AddressTools(ctx).as_tools()


