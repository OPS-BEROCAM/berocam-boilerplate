from __future__ import annotations

from typing import Any, Dict, List, Optional
from uuid import UUID

from langchain_core.tools import StructuredTool
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError

from app.graph.flags import VALID_FLAGS as f
from app.graph.tools_schemas.cuentas_facturacion import (
    ListClientesArgs,
    SelectClienteArgs,
    CreateClienteArgs,
    UpdateClienteInput,
)
from app.models import Contacto, Cliente
from app.schemas.cliente import ClienteCreate, ClienteUpdate, ClienteOut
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
            .filter(
                Contacto.user_id == self.user_id,
                Cliente.empresa_id == self.empresa_id,
            )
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

    def _to_read(self, c: Cliente, is_principal: bool = False) -> Dict[str, Any]:
        out = ClienteOut.model_validate(c).model_dump()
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
            return {
                "status": "error",
                "kind": "client_list",
                "error_code": "user_id_missing",
                "error": "Falta user_id",
            }
        if not self.empresa_id:
            return {
                "status": "error",
                "kind": "client_list",
                "error_code": "empresa_id_missing",
                "error": "Falta empresa_id",
            }

        clientes = crud_cliente.get_multi_by_user_id(
            self.db, user_id=self.user_id, empresa_id=self.empresa_id
        )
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
        refs = kw.get("refs") or {}
        args = SelectClienteArgs(**kw)

        if not self.user_id or not self.empresa_id:
            return {
                "status": "error",
                "kind": "client_select",
                "error_code": "ctx_missing",
                "error": "Falta user_id/empresa_id",
            }

        cliente = self._cliente_belongs_to_user(args.cliente_id)
        if not cliente:
            return {
                "status": "error",
                "kind": "client_select",
                "error_code": "client_forbidden",
                "error": "Cliente no pertenece al usuario o no existe",
            }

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
            return {
                "status": "error",
                "kind": "client_create",
                "error_code": "ctx_missing",
                "error": "Falta user_id/empresa_id",
            }

        obj_in = ClienteCreate(
            tipo_cliente=args.tipo_cliente,
            nombre=args.nombre,
            apellido_1=args.apellido_1,
            apellido_2=args.apellido_2,
            telefono=args.telefono,
            email=str(args.email),
            tipo_documento=args.tipo_documento,
            numero_documento=(
                args.numero_documento if args.factura_oficial else None
            ),
        )
        nuevo = crud_cliente.create(
            self.db, cliente_in=obj_in, empresa_id=self.empresa_id
        )

        try:
            cto = Contacto(
                user_id=self.user_id,
                cliente_id=nuevo.id,
                email=args.email,
                telefono=args.telefono,
            )
            if hasattr(Contacto, "principal"):
                cto.principal = True if not self._get_cliente_ids_for_user() else False
            self.db.add(cto)
            self.db.commit()
            self.db.refresh(cto)
        except Exception as e:
            self.logger.warning(
                f"[clientes_tools] No se pudo vincular Contacto: {e}"
            )

        return {
            "status": "ok",
            "kind": "client_create",
            "selected_ctx": {
                "selected_client_id": str(nuevo.id),
            },
            "updated_fields": ["created"],
        }

    # -------- helper: usa siempre el principal --------
    def _repair_principal(self, **kw) -> Dict[str, Any]:
        if not self.user_id or not self.empresa_id:
            return {
                "status": "error",
                "kind": "client_update",
                "error_code": "ctx_missing",
                "error": "Falta user_id/empresa_id",
            }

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

        kw.pop("cliente_id", None)
        payload = {**kw, "cliente_id": str(principal.id)}
        return self._update_client(**payload)

    # -------- update (la lógica de validación está en el esquema) --------
    def _update_client(self, **kw) -> Dict[str, Any]:
        # -------- VALIDACIÓN POR ESQUEMA (incluye lógica de principal) --------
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

        # -------- CONTEXTO --------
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

        # -------- PATCH SEMÁNTICO: solo campos presentes en el payload --------
        fields = args.model_fields_set  # nombres de campos que el LLM ha enviado

        # Campos base que siempre pasamos (no se usan para UPDATE, pero tu esquema los espera)
        update_kwargs: Dict[str, Any] = {
            "id": cliente.id,
            "empresa_id": getattr(cliente, "empresa_id"),
            "fecha_alta": getattr(cliente, "fecha_alta"),
            "fecha_baja": getattr(cliente, "fecha_baja"),
        }

        # Si un campo está en fields → lo incluimos (aunque sea None → se pisa a NULL)
        # Si NO está en fields → NO lo incluimos → no se toca en BD.
        for attr in (
            "tipo_cliente",
            "nombre",
            "apellido_1",
            "apellido_2",
            "telefono",
            "email",
            "numero_documento",
            "tipo_documento",
            "factura_oficial",
            "sexo",
            "nacionalidad",
            "fecha_nacimiento",
        ):
            if attr in fields:
                update_kwargs[attr] = getattr(args, attr)

        # Construimos el DTO solo con los campos que realmente queremos actualizar
        upd = ClienteUpdate(**update_kwargs)

        # -------- CAMBIOS DETECTADOS (solo sobre los campos del patch) --------
        changes: List[str] = []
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
            "sexo": getattr(cliente, "sexo", None),
            "nacionalidad": getattr(cliente, "nacionalidad", None),
            "fecha_nacimiento": getattr(cliente, "fecha_nacimiento", None),
        }

        for k, v in upd.model_dump(exclude_unset=True).items():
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

        return {
            "status": "ok",
            "kind": "client_update",
            "selected_ctx": {
                "selected_client_id": str(updated.id),
            },
            "is_principal": args.is_principal,
            "is_valid": args.is_valid,
            "updated_fields": changes,
        }
    
    # -------- tools --------
    def as_tools(self):
        return [
            StructuredTool.from_function(
                name="seleccionar_cuenta_tool",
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
                    "allow": [[f.USR_HAS_DATA_CONTACT]],
                    "policy": [],
                    "level": 1,
                    "priority": 2,
                    "confirmation": "None",
                    "intent_object": "seleccionar:cuenta",
                    "final_flags":f.CLIENT_SELECTED
                },
            ),
            # StructuredTool.from_function(
            #     name="tool_validate_principal_client",
            #     description=(
            #         "ENTITY=cuenta. Actualiza y valida la cuenta de facturación principal del usuario, "
            #         "parcialmente creada por defecto. Usa los datos del payload junto con los datos "
            #         "existentes en contexto (client_list_raw). Si la cuenta principal quedaría con "
            #         "datos obligatorios incompletos, la validación del esquema fallará y la tool no se ejecutará."
            #     ),
            #     func=self._repair_principal,
            #     args_schema=UpdateClienteInput,
            #     tags=["client", "write"],
            #     metadata={
            #         "domain": "client",
            #         "allow": [[f.PRINCIPAL_NOT_VALIDATED, f.USR_HAS_DATA_CONTACT]],
            #         "policy": [[f.PRINCIPAL_NOT_VALIDATED, f.USR_HAS_DATA_CONTACT]],
            #         "level": 1,
            #         "priority": 2,
            #         "confirmation": "None",
            #         "intent_object": "validar:cuenta_principal",
            #     },
            # ),
            StructuredTool.from_function(
                name="actualizar_cuenta_tool",
                description=(
                    "ENTITY=cuenta. Actualiza una cuenta de facturación existente. "
                    "Proporciona únicamente los campos que cambian. El esquema `UpdateClienteInput` "
                    "usará el contexto `refs.client_ctx.client_list_raw` para completar los datos "
                    "y, si la cuenta es principal, validará que no falte ningún dato obligatorio. "
                    "Si el esquema pasa, la actualización no debería fallar por reglas de negocio."
                ),
                func=self._update_client,
                args_schema=UpdateClienteInput,
                tags=["client", "write"],
                metadata={
                    "domain": "client",
                    "allow": [f.USR_HAS_DATA_CONTACT],
                    "forbid": [],
                    "write": True,
                    "policy": [],
                    "level": 1,
                    "priority": 3,
                    "confirmation": "Runtime",
                    "intent_object": "actualizar:cuenta",
                    "final_flags": f.CLIENT_SELECTED
                },
            ),
            StructuredTool.from_function(
                name="crear_cuenta_tool",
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
                    "final_flags":f.CLIENT_SELECTED
                },
            ),
        ]


def build_tools(ctx: Dict[str, Any]):
    return ClienteTools(ctx).as_tools()
