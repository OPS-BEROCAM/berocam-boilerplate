from __future__ import annotations

from typing import Any, Dict, List, Optional
from uuid import UUID
from langchain_core.tools import StructuredTool
#from app.graph.idempotent_mixin import 
# Esquema de entrada (interfaz de tool)
from app.graph.tools_schemas import UpdateUserArgs

# Modelo de negocio (Pydantic) y CRUD existentes
from app.schemas.user import UserUpdate
from app.models import User
from app.crud.user import update_user as crud_update_user
from app.graph.flags import VALID_FLAGS as f


class UserTools:
    """
    Herramientas del dominio 'usuario'.
    - Mantiene contexto (db, user_id, logger).
    - Expone métodos que aceptan **kw (coinciden con los campos del args_schema).
    """

    def __init__(self, ctx: Dict[str, Any]):
        self.db = ctx["db"]
        self.user_id: Optional[UUID] = ctx["user_id"]
        self.session_id: str = str(ctx["session_id"])
        self.logger = ctx["logger"]


   
    # --------------------------
    #  MÉTODOS DE NEGOCIO (aceptan **kw)
    # --------------------------
    def _update_user(self, **kw) -> Dict[str, Any]:
        """
        Método llamado por la tool. Recibe kwargs validados por args_schema.
        Para  asegurar normalización incluso cuando se llame fuera de LC,
        se valida de nuevo: args = UpdateUserArgs(**kw) y usar args.model_dump().
        """
        # (Opcional) re-parse para garantizar normalización incluso si el tool se llama directo:
        args = UpdateUserArgs(**kw)
        data = args.model_dump(exclude_none=False)

        self.logger.info("tool_update_user args=%s", data)

 

        # 2) Payload con campos relevantes obtenidos como argumentos 
        payload = {
            "nombre":     data.get("nombre"),
            "apellido_1": data.get("apellido_1"),
            "apellido_2": data.get("apellido_2"),
            "email":      data.get("email"),
            "telefono_contacto": data.get("telefono_contacto"),
        }

        # 3) Regla rápida de protección (por si alguien saltase validación)
        if not any(v is not None for k, v in payload.items() if k != "apellido_2"):
            self.logger.info("tool_update_user return = %s", "status: error,kind: user_update,error: no_fields")
            return {"status": "error", "kind": "user_update", "error": "no_fields"}

        # 4) Comprobaciones de usuario destino
        if not self.user_id:
            self.logger.info("tool_update_user return = %s", "status: error,kind: user_update,error: user_id_missing")
            return {"status": "error", "kind": "user_update", "error": "user_id_missing"}

        db_user: Optional[User] = self.db.query(User).filter(User.id == self.user_id).first()
        if not db_user:
            self.logger.info("tool_update_user return = %s", "status: error,kind: user_update,error: user_not_found")
            return {"status": "error", "kind": "user_update", "error": "user_not_found"} 

        # 5) Convertimos a modelo de negocio (DB)
        #payload_no_none = {k: v for k, v in payload.items() if v is not None}

        user_in = UserUpdate.model_validate(payload, strict=False)

        # 6) Campos que realmente cambian (informativo)
        updated_fields = [
            k for k, v in payload.items()
            if  getattr(db_user, k, None) != v
        ]

        # 7) Ejecutamos CRUD si hay cambios
        if updated_fields:
            crud_update_user(session=self.db, db_user=db_user, user_in=user_in)

        # 8) Respuesta, devuelve el contexto de usuario actualizado
        return {
            "status": "ok",
            "kind": "user_update",
            "user_ctx":{
                 "nombre": getattr(payload,"nombre",db_user.nombre),
                 "email": getattr(payload,"email",db_user.email),
                 "apellido_1":getattr(payload,"apellido_1",db_user.apellido_1),
                 "apellido_2":getattr(payload,"apellido_2",db_user.apellido_2),
                 "telefono_contacto":getattr(payload,"telefono_contacto",db_user.telefono_contacto)
            },
            "updated_fields":updated_fields
        }

    def as_tools(self) -> List[Any]:
        """
        Convierte los métodos en herramientas LangChain.
        Usamos StructuredTool.from_function con args_schema para:
        - documentar (OpenAPI/JSON Schema),
        - validar y normalizar entrada,
        - y pasar kwargs a la función/método.
        """
        update_user_tool = StructuredTool.from_function(
            name="actualizar_usuario_tool",   # ← nombre visible para el LLM
            description=(
                "ENTITY=usuario. Crea o actualiza los datos de contacto del usuario "
                "(nombre, apellidos, email, telefono). "
                "Se utiliza cuando el usuario habla de su nombre o sus datos de contacto. "
                "El usuario no puede contratar si no dispone de datos de contacto válidos, "
                "pero esta operación no crea direcciones, cuentas ni órdenes por sí misma. "
                "No usarla para gestionar direcciones, cuentas de facturación ni órdenes."
            ),
            func=self._update_user,
            args_schema=UpdateUserArgs,
            tags=["user", "write"],
            metadata={
                "version": "v1",
                "domain": "user",
                "dedupe": {
                    "enabled": True,
                    "strategy": "user_update_v1",
                    "scope": "user",
                    "cooldown_seconds": 300,
                    "success_statuses": ["ok", "already_current"],
                },
                "write": True,
                "allow": [],
                "forbid": [["user_data_unchaged"]],
                "policies": [[f.USR_WITHOUT_DATA_CONTACT]],
                "confirmation": "Runtime",
                "level": 0,
                "priority": 0,
                "intent_object": "actualizar:usuario",
                "allowed_procedures": [
                    "crear:orden:*",
                    "actualizar:orden:*",
                    "eliminar:orden:*",
                    "crear:pase_invitados:*",
                    "crear:solicitud_ayuda:*",
                    "actualizar:base",
                ],
                "final_flags":""

            },
        )

        return [update_user_tool]


# Punto de entrada para el autoload desde make_tools(...)
def build_tools(ctx: Dict[str, Any]) -> List[Any]:
    """
    Requerido por make_tools: instancia la clase y devuelve la lista de tools exportadas.
    """
    return UserTools(ctx).as_tools()
