from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field
from langchain_core.tools import StructuredTool


class CancelarProcedimientoArgs(BaseModel):
    """Cancela el procedimiento actual y devuelve mensaje al usuario."""

    procedimiento: str = Field(
        ...,
        description="Procedimiento actual a cancelar (ej: crear:orden:address).",
    )
    message_to_user: str = Field(
        ...,
        description="Mensaje final para mostrar al usuario tras cancelar el procedimiento.",
    )
    refs: Optional[Dict[str, Any]] = Field(default=None, exclude=True)


class CancelarProcedimientoToolImpl:
    def __init__(self, ctx: Dict[str, Any]):
        self.ctx = ctx
        self.log = ctx.get("logger")

    def run(
        self,
        procedimiento: str,
        message_to_user: str,
        refs: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        return {
            "status": "ok",
            "kind": "cancel_procedure",
            "procedimiento": procedimiento,
            "message_to_user": message_to_user or "",
        }


def build_tools(ctx: Dict[str, Any]) -> List[Any]:
    impl = CancelarProcedimientoToolImpl(ctx)

    tool = StructuredTool.from_function(
        func=impl.run,
        name="cancelar_procedimiento_tool",
        description=(
            "Cancela el procedimiento actual y reinicia el flujo a determinar:procedimiento. "
            "Debe incluir siempre `procedimiento` y `message_to_user`."
        ),
        args_schema=CancelarProcedimientoArgs,
    )

    tool.metadata = {
        "write": True,
        "confirmation": "None",
        "allow": [],
        "policies": [],
        "returns": {"status": "ok", "procedimiento": "str", "message_to_user": "str"},
        "intent_object": "cancelar:procedimiento",
        "allowed_procedures": [
            "crear:orden:*",
            "actualizar:orden:*",
            "eliminar:orden:*",
            "crear:pase_invitados:*",
            "actualizar:base:*",
            "crear:acceso",
            "actualizar:acceso",
            "eliminar:acceso",
            "consultar:cuotas",
        ],
        "final_flags": [],
    }

    return [tool]
