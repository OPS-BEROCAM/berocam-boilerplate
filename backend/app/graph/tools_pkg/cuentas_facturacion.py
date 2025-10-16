from __future__ import annotations
from typing import Any, Dict, List, Optional
from uuid import UUID
from app.graph.tools_schemas.cuentas_facturacion import UpdateClienteArgs
from app.schemas.cliente import ClienteUpdate, TipoCliente
from langchain_core.tools import StructuredTool
        # sin args, pero respetamos contrato
from app.graph.tools_schemas.cuentas_facturacion import ValidateClientePrincipalArgs
from pydantic import EmailStr, ValidationError,TypeAdapter

from app.graph.tools_schemas.cuentas_facturacion import (
    ListClientesArgs, SelectClienteArgs, CreateClienteArgs, UpdateClienteArgs,ValidateClientePrincipalArgs
)
from app.graph.flags import VALID_FLAGS as f

from app.models import Contacto, Cliente
from app.schemas.cliente import ClienteCreate, ClienteUpdate, ClienteOut, TipoCliente
from app.crud.cliente import crud_cliente


class ClienteTools:
    def __init__(self, ctx: Dict[str, Any]):
        self.db = ctx["db"]
        self.user_id: Optional[UUID] = ctx.get("user_id")
        self.empresa_id: Optional[UUID] = ctx.get("empresa_id")
        self.session_id: str = str(ctx["session_id"])
        self.logger = ctx["logger"]

    # -------- helpers --------
    def _get_cliente_ids_for_user(self) -> List[UUID]:
        if not self.user_id or not self.empresa_id:
            return []
        rows = (
            self.db.query(Cliente.id)
            .join(Cliente.contactos)
            .filter(Contacto.user_id == self.user_id, Cliente.empresa_id == self.empresa_id)
            .all()
        )
        return [r[0] for r in rows]

    def _cliente_belongs_to_user(self, cliente_id: UUID) -> Optional[Cliente]:
        if not self.user_id or not self.empresa_id:
            return None
        return (
            self.db.query(Cliente)
            .join(Cliente.contactos)
            .filter(
                Cliente.id == cliente_id,
                Cliente.empresa_id == self.empresa_id,
                Contacto.user_id == self.user_id,
            )
            .first()
        )

    def _to_read(self, c: Cliente) -> Dict[str, Any]:
        return ClienteOut.model_validate(c).model_dump()

    def _short_label(self, c: Cliente) -> str:
        nombre = (c.nombre or "").strip() or "(sin nombre)"
        if c.tipo_cliente == "persona":
            nombre = f"{nombre} {c.apellido_1}"
        doc = (c.numero_documento or "").strip()
        return f"{nombre} / {doc}" if doc else nombre

    # -------- list --------
    def _list_clients(self, **kw) -> Dict[str, Any]:
        ListClientesArgs(**kw)
        if not self.user_id:
            return {"status": "error", "kind": "client_list", "error_code": "user_id_missing", "error": "Falta user_id"}
        if not self.empresa_id:
            return {"status": "error", "kind": "client_list", "error_code": "empresa_id_missing", "error": "Falta empresa_id"}

        clientes = crud_cliente.get_multi_by_user_id(self.db, user_id=self.user_id, empresa_id=self.empresa_id)
        items = [{"id": str(c.id), "text": self._short_label(c)} for c in clientes]
        return {
            "status": "ok",
            "kind": "client_list",
            "client_ctx": {
               "client_list": items,
               "client_list_raw": [self._to_read(c) for c in clientes],
            },
        }

    # -------- select --------
    def _select_client(self, **kw) -> Dict[str, Any]:
        args = SelectClienteArgs(**kw)
        if not self.user_id or not self.empresa_id:
            return {"status": "error", "kind": "client_select", "error_code": "ctx_missing", "error": "Falta user_id/empresa_id"}

        cliente = self._cliente_belongs_to_user(args.cliente_id)
        if not cliente:
            return {"status": "error", "kind": "client_select", "error_code": "client_forbidden", "error": "Cliente no pertenece al usuario o no existe"}

        return {
            "status": "ok",
            "kind": "client_select",
            "client_ctx": {
                "selected_client_id": str(cliente.id),
                "selected_client": self._to_read(cliente),
            },
            "updated_fields": [],
        }

    # -------- create --------
    def _create_client(self, **kw) -> Dict[str, Any]:
        args = CreateClienteArgs(**kw)
        if not self.user_id or not self.empresa_id:
            return {"status": "error", "kind": "client_create", "error_code": "ctx_missing", "error": "Falta user_id/empresa_id"}

        obj_in = ClienteCreate(
            tipo_cliente=args.tipo_cliente,
            nombre=args.nombre,
            apellido_1=args.apellido_1,
            apellido_2=args.apellido_2,
            telefono=args.telefono,
            email=str(args.email),
            tipo_documento=args.tipo_documento,
            numero_documento=args.numero_documento if args.factura_oficial else None,
        )
        nuevo = crud_cliente.create(self.db, cliente_in=obj_in, empresa_id=self.empresa_id)

        # Vincular contacto al usuario
        try:
            cto = Contacto(user_id=self.user_id, cliente_id=nuevo.id, empresa_id=self.empresa_id)
            if hasattr(Contacto, "principal"):
                # Marca principal si es el primero del usuario
                cto.principal = True if not self._get_cliente_ids_for_user() else False
            self.db.add(cto)
            self.db.commit()
            self.db.refresh(cto)
        except Exception as e:
            self.logger.warning(f"[clientes_tools] No se pudo vincular Contacto: {e}")

        return {
            "status": "ok",
            "kind": "client_create",
            "client_ctx": {
                "selected_client_id": str(nuevo.id),
                "selected_client": self._to_read(nuevo),
            },
            "updated_fields": ["created"],
        }

    # -------- update (validación con estado efectivo) --------
    # --- UPDATE: valida estado final (BD ∪ payload) ---
    def _update_client(self, **kw) -> Dict[str, Any]:
        from pydantic import EmailStr


        args = UpdateClienteArgs(**kw)

        # Contexto mínimo
        if not self.user_id or not self.empresa_id:
            return {"status": "error", "kind": "client_update", "error_code": "ctx_missing", "error": "Falta user_id/empresa_id"}

        # Autorización / existencia
        cliente = self._cliente_belongs_to_user(args.cliente_id)
        if not cliente:
            return {"status": "error", "kind": "client_update", "error_code": "client_forbidden", "error": "Cliente no pertenece al usuario o no existe"}

        # ---- Estado final (BD ∪ payload) ----
        tipo_final = args.tipo_cliente if "tipo_cliente" in args.model_fields_set else cliente.tipo_cliente
        nombre_final = (args.nombre if "nombre" in args.model_fields_set else cliente.nombre) or ""
        apellido1_final = (args.apellido_1 if "apellido_1" in args.model_fields_set else cliente.apellido_1) or ""
        email_final = (str(args.email) if "email" in args.model_fields_set and args.email is not None else (cliente.email or "")).strip()
        factura_final = args.factura_oficial if "factura_oficial" in args.model_fields_set else bool(getattr(cliente, "factura_oficial", False))
        numero_doc_final_raw = (args.numero_documento if "numero_documento" in args.model_fields_set else getattr(cliente, "numero_documento", None))
        numero_doc_final = (numero_doc_final_raw or "").strip()
        telefono_final = (args.telefono if "telefono" in args.model_fields_set else getattr(cliente, "telefono", "")) or ""

        # ---- Validaciones de estado final ----
        missing: List[str] = []
        warnings: List[str] = []

        if tipo_final == TipoCliente.persona:
            if not nombre_final.strip():
                missing.append("nombre (persona)")
            if not apellido1_final.strip():
                missing.append("apellido_1 (persona)")
        elif tipo_final == TipoCliente.empresa:
            if not nombre_final.strip():
                missing.append("nombre (empresa)")
        else:
            missing.append("tipo_cliente (desconocido)")

        if not email_final:
            missing.append("email (obligatorio)")
        else:
            try:
                email_adapter = TypeAdapter(EmailStr)
                valid_email = email_adapter.validate_python("user@example.com")
            except Exception:
                missing.append("email (formato inválido)")

        if factura_final and not numero_doc_final:
            missing.append("numero_documento (NIF/RNC obligatorio con factura_oficial)")
        if factura_final and not (telefono_final or "").strip():
            warnings.append("telefono recomendado con factura_oficial")

        if missing:
            return {
                "status": "error",
                "kind": "client_update",
                "error_code": "invalid_final_state",
                "error": "El cambio solicitado dejaría el cliente en estado inválido.",
                "missing_fields": missing,
                "warnings": warnings,
                "hint": "Incluye los campos mínimos del tipo final y NIF si factura_oficial.",
            }

        # ---- Construir DTO de update (solo campos enviados) ----
        upd = ClienteUpdate(
            id=cliente.id,
            tipo_cliente=args.tipo_cliente if "tipo_cliente" in args.model_fields_set else None,
            nombre=args.nombre if "nombre" in args.model_fields_set else None,
            apellido_1=args.apellido_1 if "apellido_1" in args.model_fields_set else None,
            apellido_2=args.apellido_2 if "apellido_2" in args.model_fields_set else None,
            telefono=args.telefono if "telefono" in args.model_fields_set else None,
            email=str(args.email) if "email" in args.model_fields_set and args.email is not None else None,
            numero_documento=args.numero_documento if "numero_documento" in args.model_fields_set else None,
            tipo_documento=args.tipo_documento if "tipo_documento" in args.model_fields_set else None,
            # metadatos requeridos por tu schema
            fecha_alta=getattr(cliente, "fecha_alta"),
            empresa_id=getattr(cliente, "empresa_id"),
            fecha_baja=getattr(cliente, "fecha_baja"),
        )

        # Cambios detectados (pre-commit)
        changes: List[str] = []
        for k, v in upd.model_dump(exclude_none=True).items():
            if k in ("id", "empresa_id", "fecha_alta"):
                continue
            if getattr(cliente, k) != v:
                changes.append(k)

        updated = crud_cliente.update(self.db, db_obj=cliente, cliente_in=upd)

        return {
            "status": "ok",
            "kind": "client_update",
            "client_ctx": {
                "selected_client_id": str(updated.id),
                "selected_client": self._to_read(updated),
            },
            "updated_fields": changes,
            "warnings": warnings,
        }



    def _get_principal_client(self) -> Optional[Cliente]:
        """
        Devuelve el cliente 'principal' del usuario en la empresa actual.
        Si el modelo Contacto.principal existe, prioriza principal=True.
        Si no existe o no hay principal marcado, devuelve el primero por fecha_alta asc.
        """
        q = (
            self.db.query(Cliente)
            .join(Cliente.contactos)
            .filter(
                Contacto.user_id == self.user_id,
                Cliente.empresa_id == self.empresa_id,
            )
        )
        # si existe 'principal', prioriza
        if hasattr(Contacto, "principal"):
            q = q.order_by(Contacto.principal.desc(), Cliente.fecha_alta.asc())
        else:
            q = q.order_by(Cliente.fecha_alta.asc())
        return q.first()


    def _validate_principal(self, **kw) -> Dict[str, Any]:


        ValidateClientePrincipalArgs(**kw)

        if not self.user_id or not self.empresa_id:
            return {
                "status": "error",
                "kind": "client_validate_principal",
                "error_code": "ctx_missing",
                "error": "Falta user_id/empresa_id en el contexto",
            }

        cliente = self._get_principal_client()
        if not cliente:
            # No hay cliente asociado: se requiere creación
            return {
                "status": "ok",
                "kind": "client_validate_principal",
                "needs_update": True,
                "reason": "no_client",
                "message": "No existe cuenta de facturación principal para el usuario.",
                "warnings": [],
                "client_ctx": {
                    "principal_client_id": None,
                    "principal_client": None,
                },
            }

        missing: List[str] = []
        warnings: List[str] = []

        # Normalizaciones ligeras
        tipo = getattr(cliente, "tipo_cliente", None)
        nombre = (cliente.nombre or "").strip()
        apellido_1 = (getattr(cliente, "apellido_1", "") or "").strip()
        email = (cliente.email or "").strip()
        factura_oficial = bool(getattr(cliente, "factura_oficial", False))
        numero_documento = (getattr(cliente, "numero_documento", "") or "").strip()
        telefono = (getattr(cliente, "telefono", "") or "").strip()

        # Reglas por tipo
        from app.schemas.cliente import TipoCliente
        if tipo == TipoCliente.persona:
            if not nombre:
                missing.append("nombre (persona)")
            if not apellido_1:
                missing.append("apellido_1 (persona)")
        elif tipo == TipoCliente.empresa:
            if not nombre:
                missing.append("nombre (empresa)")
        else:
            # Si por cualquier motivo no hay tipo, pedimos al menos nombre
            if not nombre:
                missing.append("nombre")

        # Email obligatorio + formato válido
        if not email:
            missing.append("email (obligatorio)")
        else:
            try:
                email_adapter = TypeAdapter(EmailStr)
                valid_email = email_adapter.validate_python("user@example.com")
            except ValidationError:
                missing.append("email (formato inválido)")

        # Factura oficial ⇒ NIF/RNC obligatorio; teléfono recomendado (warning)
        if factura_oficial:
            if not numero_documento:
                missing.append("numero_documento (NIF/RNC obligatorio con factura_oficial)")
            if not telefono:
                warnings.append("telefono recomendado con factura_oficial")

        needs_update = len(missing) > 0

        return {
            "status": "ok",
            "kind": "client_validate_principal",
            "needs_update": needs_update,
            "missing_fields": missing,
            "warnings": warnings,
            "client_ctx": {
                "principal_client_id": str(cliente.id),
                "principal_client": self._to_read(cliente),
            },
            "message": (
                "La cuenta principal requiere actualización." if needs_update
                else "La cuenta principal cumple los requisitos."
            ),
        }

    # -------- export --------
    def as_tools(self):
        return [
            StructuredTool.from_function(
                name="tool_list_user_clients",
                description="Lista las cuentas de facturación del usuario actual.",
                func=self._list_clients,
                args_schema=ListClientesArgs,
                tags=["client", "read"],
                metadata={"domain":"client",
                          
                          "level":1,"priority":0,"confirmation":True},
            ),
            StructuredTool.from_function(
                name="tool_select_client",
                description="Selecciona una cuenta de facturación del usuario.",
                func=self._select_client,
                args_schema=SelectClienteArgs,
                tags=["client", "read"],
                metadata={"domain":"client",
                          "allow": [],
                          "policy":[["client_not_selected" ]],
                          "level":1,"priority":1,"confirmation":False},
            ),
            StructuredTool.from_function(
                name="tool_create_client",
                description="Crea una cuenta de facturación (valida persona/empresa, email obligatorio y NIF si factura oficial).",
                func=self._create_client,
                args_schema=CreateClienteArgs,
                tags=["client", "write"],
                metadata={"domain":"client",
                          "allow": [],
                          "forbid": [],
                          "policy":[],
                          "level":1,"priority":1,"confirmation":True},
            ),
            StructuredTool.from_function(
                name="tool_update_client",
                description="Actualiza una cuenta de facturación (valida con estado efectivo).",
                func=self._update_client,
                args_schema=UpdateClienteArgs,
                tags=["client", "write"],
                metadata={"domain":"client",
                          "allow": [],
                          "forbid": [],
                          "policy":["principal_not_validated"],
                          "level":1,"priority":2,"confirmation":True},
            ),
             StructuredTool.from_function(
                name="tool_validate_principal_client",
                description="Valida si la cuenta de facturación principal del usuario cumple los requisitos (persona/empresa, email, NIF si factura oficial).",
                func=self._validate_principal,
                args_schema=ValidateClientePrincipalArgs,
                tags=["client", "read"],
                metadata={
                    "domain": "client",
                    "level": 1,
                    "priority": 0,
                    "confirmation": False,
                    "dedupe": {"enabled": True, "strategy": "client_validate_principal_v1", "scope": "session", "cooldown_seconds": 30, "success_statuses": ["ok"]},
                },
            ),
        ]

def build_tools(ctx: Dict[str, Any]):
    return ClienteTools(ctx).as_tools()
