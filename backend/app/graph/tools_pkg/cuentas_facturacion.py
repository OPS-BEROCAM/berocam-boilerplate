from __future__ import annotations
from typing import Any, Dict, List, Optional
from uuid import UUID
from app.schemas.cliente import ClienteUpdate, TipoCliente
from langchain_core.tools import StructuredTool
        # sin args, pero respetamos contrato
from app.graph.tools_schemas.cuentas_facturacion import ValidateClientePrincipalArgs
from pydantic import EmailStr, ValidationError,TypeAdapter
from sqlalchemy.exc import IntegrityError
from app.graph.flags import VALID_FLAGS as f
from app.graph.tools_schemas.cuentas_facturacion import (
    ListClientesArgs, SelectClienteArgs, CreateClienteArgs, UpdateClienteInput,ValidateClientePrincipalArgs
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

    def _to_read(self, c: Cliente, is_principal = False) -> Dict[str, Any]:
        out=  ClienteOut.model_validate(c).model_dump()
        return out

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
            "selected_ctx": {
                "selected_client_id": str(cliente.id),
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
            cto = Contacto(user_id=self.user_id, cliente_id=nuevo.id, email = args.email,telefono=args.telefono)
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
            "selected_ctx": {
                "selected_client_id": str(nuevo.id),
                
            },
            "updated_fields": ["created"],
        }

    def _repair_principal(self, **kw) -> dict:
        """
        Actualiza el CLIENTE PRINCIPAL del usuario actual reutilizando _update_client.
        Reutiliza el esquema UpdateClienteInput: añade el cliente_id del principal
        y delega en _update_client. Ignora cualquier cliente_id entrante.
        """
        # --- contexto ---
        if not self.user_id or not self.empresa_id:
            return {
                "status": "error",
                "kind": "client_update",
                "error_code": "ctx_missing",
                "error": "Falta user_id/empresa_id",
            }

        # --- localizar principal ---
        principal = crud_cliente.get_principal_by_user_id(
            self.db, user_id=self.user_id, empresa_id=self.empresa_id
        )
        if not principal or not getattr(principal, "id", None):
            return {
                "status": "error",
                "kind": "client_update",
                "error_code": "principal_not_found",
                "error": "No existe cliente principal para este usuario.",
            }

        # --- construir payload y delegar ---
        # 1) Nunca confiar en un cliente_id entrante: lo eliminamos si vino
        kw.pop("cliente_id", None)

        # 2) Añadimos el id del principal y reutilizamos toda la validación de _update_client
        payload = {**kw, "cliente_id": str(principal.id)}
 
        return self._update_client(**payload)


    def _update_client(self, **kw) -> dict:
    # -------- VALIDACIÓN INICIAL --------
        refs = kw.get("refs") or {}
        try:
            args = UpdateClienteInput.model_validate({**kw, "refs": refs})
        except ValidationError as e:
            return {
                "status": "error",
                "kind": "client_update",
                "error_code": "validation_failed",
                "error": "Errores de validación en los datos de entrada.",
                "validation_errors": e.errors(),
            }

        # -------- CONTEXTO DE EJECUCIÓN --------
        if not self.user_id or not self.empresa_id:
            return {
                "status": "error",
                "kind": "client_update",
                "error_code": "ctx_missing",
                "error": "Falta user_id/empresa_id",
            }

        # -------- AUTORIZACIÓN / EXISTENCIA --------
        cliente = self._cliente_belongs_to_user(args.cliente_id)
        if not cliente:
            return {
                "status": "error",
                "kind": "client_update",
                "error_code": "client_forbidden",
                "error": "Cliente no pertenece al usuario o no existe",
            }

        # -------- DTO DE UPDATE --------
        upd = ClienteUpdate(
            id=cliente.id,
            tipo_cliente=args.tipo_cliente if "tipo_cliente" in args.model_fields_set else None,
            nombre=args.nombre if "nombre" in args.model_fields_set else None,
            apellido_1=args.apellido_1 if "apellido_1" in args.model_fields_set else None,
            apellido_2=args.apellido_2 if "apellido_2" in args.model_fields_set else None,
            telefono=args.telefono if "telefono" in args.model_fields_set else None,
            email=(str(args.email) if "email" in args.model_fields_set and args.email is not None else None),
            numero_documento=args.numero_documento if "numero_documento" in args.model_fields_set else None,
            tipo_documento=args.tipo_documento if "tipo_documento" in args.model_fields_set else None,
            factura_oficial=(args.factura_oficial if "factura_oficial" in args.model_fields_set else None),
            fecha_alta=getattr(cliente, "fecha_alta"),
            empresa_id=getattr(cliente, "empresa_id"),
            fecha_baja=getattr(cliente, "fecha_baja"),
        )

        # -------- CAMBIOS DETECTADOS --------
        changes = []
        current_snapshot = {
            "tipo_cliente": cliente.tipo_cliente,
            "nombre": cliente.nombre,
            "apellido_1": cliente.apellido_1,
            "apellido_2": cliente.apellido_2,
            "telefono": cliente.telefono,
            "email": cliente.email,
            "numero_documento": cliente.numero_documento,
            "tipo_documento": cliente.tipo_documento,
            "factura_oficial": getattr(cliente, "factura_oficial", False),
        }
        for k, v in upd.model_dump(exclude_none=True).items():
            if k in ("id", "empresa_id", "fecha_alta", "fecha_baja"):
                continue
            if current_snapshot.get(k) != v:
                changes.append(k)

        # -------- ACTUALIZAR --------
        try:
            updated = crud_cliente.update(self.db, db_obj=cliente, cliente_in=upd)
        except IntegrityError as e:
            self.db.rollback()
            s = str(getattr(e, "orig", e))
            if "2627" in s or "2601" in s or "UNIQUE" in s.upper():
                return {
                    "status": "error",
                    "kind": "client_update",
                    "error_code": "duplicate_document",
                    "error": "Ya existe un cliente con ese documento",
                }
            raise

        # -------- ¿ES PRINCIPAL? --------
        principal = crud_cliente.get_principal_by_user_id(self.db, user_id=self.user_id, empresa_id=self.empresa_id)
        is_principal = bool(principal and getattr(principal, "id", None) == getattr(cliente, "id", None))

        return {
            "status": "ok",
            "kind": "client_update",
            "selected_ctx": {
                "selected_client_id": str(updated.id),
            },
            "is_principal": is_principal,
            "is_valid": args.is_valid,
            "updated_fields": changes,
        }   


        

    def _validate_principal(self, **kw) -> Dict[str, Any]:


        ValidateClientePrincipalArgs(**kw)

        if not self.user_id or not self.empresa_id:
            return {
                "status": "error",
                "kind": "client_validate_principal",
                "error_code": "ctx_missing",
                "error": "Falta user_id/empresa_id en el contexto",
            }

        cliente = crud_cliente.get_principal_by_user_id(self.db, user_id=self.user_id, empresa_id=self.empresa_id)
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
                missing.append("falta nombre (persona) ")
            if not apellido_1:
                missing.append("falta apellido_1 (persona) ")
        elif tipo == TipoCliente.empresa:
            if not nombre:
                missing.append("falta nombre (empresa)")
        else:
            # Si por cualquier motivo no hay tipo, pedimos al menos nombre
            if not nombre:
                missing.append("falta nombre")

        # Email obligatorio + formato válido
        if not email:
            missing.append("falta email (obligatorio)")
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
           missing.append("teléfono requerido")

        needs_update = len(missing) > 0

        return {
            "status": "ok",
            "kind": "client_validate_principal",
            "needs_update": needs_update,
            "missing_fields": missing,
            "warnings": warnings,
            "selected_ctx": {
                "principal_client_id": str(cliente.id),
                

                    
            },
            "message": (
                "La cuenta principal requiere actualización." if needs_update
                else "La cuenta principal cumple los requisitos."
            ),
        }
     
    # --------   --------
    def as_tools(self):
        return [
            # StructuredTool.from_function(
            #     name="tool_list_clients",
            #     description="ENTITY=cuenta. Lista las cuentas de facturación del usuario. Usar solo si el usuario lo pide explícitamente.",
            #     func=self._list_clients,
            #     args_schema=ListClientesArgs,
            #     tags=["client", "read"],
            #     metadata={"domain": "client", "level": 1, "priority": 0, "confirmation": "None"},
            # ),
            StructuredTool.from_function(
                name="tool_select_client",
                description=(
                    "ENTITY=cuenta. Selecciona una cuenta de facturación del usuario ya existente. "
                    "Debes pasar el id de la cuenta seleccionada, obteniéndolo de la lista disponible en "
                    "llm_ctx.views.client.client_list. No crea ni modifica cuentas, solo selecciona cuál usar."
                ),
                func=self._select_client,
                args_schema=SelectClienteArgs,
                tags=["client", "write"],
                metadata={
                    "domain": "client",
                    "allow": [[f.USR_HAS_DATA_CONTACT, f.PRINCIPAL_VALIDATED]],
                    "policy": [[f.CLIENT_NOT_SELECTED, f.PRINCIPAL_VALIDATED, f.USR_HAS_DATA_CONTACT]],
                    "level": 1,
                    "priority": 2,
                    "confirmation": "None",
                    "intent_object": "seleccionar:cuenta",       
                },

            ),
            StructuredTool.from_function(
                name="tool_validate_principal_client",
                description=(
                    "ENTITY=cuenta. Actualiza y valida la cuenta de facturación principal del usuario, "
                    "parcialmente creada por defecto. Esta cuenta debe quedar correctamente cumplimentada "
                    "antes de poder contratar o crear nuevas cuentas. No modifica direcciones ni órdenes."
                ),
                func=self._repair_principal,
                args_schema=UpdateClienteInput,
                tags=["client", "write"],
                metadata={
                    "domain": "client",
                    "allow": [[f.PRINCIPAL_NOT_VALIDATED, f.USR_HAS_DATA_CONTACT]],
                    "policy": [[f.PRINCIPAL_NOT_VALIDATED, f.USR_HAS_DATA_CONTACT]],
                    "level": 1,
                    "priority": 2,
                    "confirmation": "None",
                    "intent_object": "validar:cuenta_principal",
                },
            ),
            StructuredTool.from_function(
                name="tool_update_client",
                description=(
                    "ENTITY=cuenta. Actualiza una cuenta de facturación existente (con estado efectivo). "
                    "Úsala cuando el usuario quiera cambiar datos de una cuenta ya seleccionada. "
                    "Al preparar el payload para `tool_update_client` proporciona únicamente los argumentos "
                    "del esquema cuyos valores hayan sido modificados por el usuario. No crea nuevas cuentas."
                ),
                func=self._update_client,
                args_schema=UpdateClienteInput,
                tags=["client", "write"],
                metadata={
                    "domain": "client",
                    "allow": [[f.USR_HAS_DATA_CONTACT, f.PRINCIPAL_VALIDATED]],
                    "forbid": [],
                    "write": True,
                    "policy": [],
                    "level": 1,
                    "priority": 3,
                    "confirmation": "Runtime",
                    "intent_object": "actualizar:cuenta",

                },
            ),
            StructuredTool.from_function(
                name="tool_create_client",
                description=(
                    "ENTITY=cuenta. Crea una nueva cuenta de facturación del usuario "
                    "(persona/empresa, email obligatorio y documento fiscal si se requiere factura oficial). "
                    "Antes de crear una nueva cuenta, ofrece al usuario seleccionar una de las cuentas existentes. "
                    "No modifica direcciones ni órdenes directamente."
                ),
                func=self._create_client,
                args_schema=CreateClienteArgs,
                tags=["client", "write"],
                metadata={
                    "domain": "client",
                    "allow": [[f.USR_HAS_DATA_CONTACT, f.PRINCIPAL_VALIDATED]],
                    "forbid": [],
                    "policy": [],
                    "level": 1,
                    "priority": 2,
                    "confirmation": "Runtime",
                    "intent_object": "crear:cuenta",

                },
            ),
        ]


def build_tools(ctx: Dict[str, Any]):
    return ClienteTools(ctx).as_tools()
