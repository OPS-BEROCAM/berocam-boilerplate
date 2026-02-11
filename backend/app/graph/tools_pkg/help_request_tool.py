# app/tools/request_help_tool.py
from __future__ import annotations

from typing import Any, Dict, List, Optional
from uuid import UUID
from langchain_core.tools import StructuredTool
from app.graph.flags import VALID_FLAGS as f
# Args schema de la tool (Pydantic)
from app.graph.tools_schemas.help_request import RequestHelpArgs  # → summary:str, kind: Literal['user_request','bot_issue'], user_id?:UUID

# Modelo/CRUD existentes
from app.schemas.help_request import HelpRequestCreate, HelpRequestOut
from app.crud.help_request import crud_help_request
from app.graph.tools_schemas.help_request import RequestHelpArgs


class HelpRequestTools:
    """
    Tools del dominio 'help_request'.
    - Mantiene contexto (db, empresa_id, user_id, session_id, logger).
    - Expone métodos **kw validados** por args_schema.
    """
    def __init__(self, ctx: Dict[str, Any]):
        self.db = ctx["db"]
        self.logger = ctx["logger"]
        

        # session/empresa desde el contexto (no confiamos en que el LLM los pase)
        # admite que el contexto venga como ids o como objetos

        self.session_id: Optional[UUID] = ctx["session_id"]
        self.empresa_id: Optional[UUID ]= ctx["empresa_id"] 

        # user_id del canal (puede ser None; igualmente se permite pasarlo en args)
        self.user_id: Optional[UUID] = ctx.get("user_id")
    
    # --------------------------
    #  MÉTODO DE NEGOCIO
    # --------------------------
    def _request_help(self, **kw) -> Dict[str, Any]:
        """
        Crea una HelpRequest en estado 'pending' con datos mínimos.
        Usa session_id y empresa_id del contexto.
        """
        args = RequestHelpArgs(**kw)
        data = args.model_dump(exclude_none=False)

        self.logger.info("tool_request_help args=%s (ctx: session_id=%s, empresa_id=%s)",
                         data, self.session_id, self.empresa_id)
 

        # Construye el DTO de creación
        create_in = HelpRequestCreate(
            session_id=self.session_id,
            empresa_id=self.empresa_id,
            user_id=self.user_id,
            summary=data["summary"],
            kind=data["kind"],  # 'user_request' | 'bot_issue'
        )

        # Ejecuta CRUD
        obj = crud_help_request.create(self.db, create_in)

        # Normaliza salida (dict compatible con tu patrón de tools; incluye schema out)
        out = HelpRequestOut.model_validate(obj, from_attributes=True)
        result = {
            "status": "ok",
            "kind": "request_help",
            "help_request": out.model_dump(),
        }
        if "message_to_user" in getattr(args, "model_fields_set", set()):
            result["message_to_user"] = data.get("message_to_user")
        self.logger.info("tool_request_help result=%s", result)
        return result

    # --------------------------
    #  EXPORTACIÓN COMO TOOL
    # --------------------------
    def as_tools(self) -> List[Any]:
        """
        Construye la herramienta LangChain (StructuredTool.from_function).
        """
        request_help_tool = StructuredTool.from_function(
            name="crear_solicitud_ayuda_tool",
            description=(
                "ENTITY=soporte. Registra una solicitud de contacto con una persona (escalado a humano). "
                "Invócala SOLO cuando el usuario lo solicita explícitamente o cuando se producen errores en la ejecución "
                "y no puedes continuar con las demás operaciones de escritura. "
                "Campos: summary, kind ('user_request'|'bot_issue'), user_id? (opcional), "
                "message_to_user? (opcional). "
                "session_id y empresa_id se toman del contexto. "
                "No usarla para crear, modificar o cancelar datos de usuario, direcciones, cuentas u órdenes."
            ),
            func=self._request_help,
            args_schema=RequestHelpArgs,
            tags=["help_request", "read", "escalation"],
            metadata={
                "version": "v1",
                "domain": "help_request",
                "write": False,
                # Evita duplicados si el LLM insiste: misma sesión+summary+kind en poco tiempo
                "dedupe": {
                    "enabled": True,
                    "strategy": "request_help_v1",
                    "scope": "session",         # dedupe por sesión
                    "cooldown_seconds": 120,    # 2 min
                    "success_statuses": ["ok"],
                },
                "allow": [ ],
                "forbid": [],  # p.ej. [["no_empresa_ctx"]]
                "policies": [[f.USR_HAS_DATA_CONTACT]],
                "aliases": ["help_request_tool"],
                "level": 1,
                "priority": 0,
                "write": True,
                "confirmation": "Runtime",
                "intent_object": "crear:solicitud_ayuda",
                "allowed_procedures": [
                    "crear:orden:*",
                    "actualizar:orden:*",
                    "eliminar:orden:*",
                    "crear:pase_invitados:*",
                    "actualizar:base:*",
                    "crear:solicitud_ayuda:*",
                ],
                "final_flags":""

                
            },
        )
        return [request_help_tool]

# Punto de entrada para autoload desde make_tools(...)
def build_tools(ctx: Dict[str, Any]) -> List[Any]:
    return HelpRequestTools(ctx).as_tools()
