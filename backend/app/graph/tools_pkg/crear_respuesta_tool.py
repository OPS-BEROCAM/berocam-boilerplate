# app/graph/tools_pkg/crear_respuesta_tool.py
from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field
from langchain_core.tools import StructuredTool


class CrearRespuestaArgs(BaseModel):
    """Devuelve un mensaje directo al usuario sin cambiar estado."""

    msg_to_user: str = Field(
        ...,
        description="Mensaje para mostrar al usuario.",
    )
    refs: Optional[Dict[str, Any]] = Field(default=None, exclude=True)


class CrearRespuestaToolImpl:
    def __init__(self, ctx: Dict[str, Any]):
        self.ctx = ctx
        self.log = ctx.get("logger")

    def run(
        self,
        msg_to_user: str,
        refs: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        return {
            "status": "ok",
            "kind": "crear_respuesta",
            "message_to_user": msg_to_user or "",
        }


def build_tools(ctx: Dict[str, Any]) -> List[Any]:
    impl = CrearRespuestaToolImpl(ctx)

    tool = StructuredTool.from_function(
        func=impl.run,
        name="crear_respuesta_tool",
        description="Devuelve un mensaje directo al usuario sin modificar estado.",
        args_schema=CrearRespuestaArgs,
    )

    tool.metadata = {
        "write": True,
        "confirmation": "None",
        "allow": [],
        "policies": [],
        "returns": {"status": "ok", "message_to_user": "str"},
        "intent_object": "crear:respuesta",
        "allowed_procedures": ["*:*"],
        "final_flags": [],
    }

    return [tool]
