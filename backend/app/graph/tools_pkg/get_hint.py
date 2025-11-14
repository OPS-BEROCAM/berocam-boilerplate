# app/graph/tools_pkg/get_hint_tool.py
from __future__ import annotations

from typing import Any, Dict, Optional
from pydantic import BaseModel, Field, ConfigDict
from app.utils.logger import logger
from langchain_core.tools import StructuredTool
from app.graph.make_tools import Tool, ToolBuildContext  # o como se llamen en tu proyecto


class GetHintArgs(BaseModel):
    """
    Solicita al runtime una pista sobre qué herramienta de ESCRITURA usar
    para una combinación INTENT:OBJECT concreta.
    No tiene efectos de negocio por sí misma.
    """
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    intent: str = Field(
        ...,
        description="INTENT de INTENT_OBJECT_CANON (ej.: 'crear', 'actualizar', 'cancelar', etc.)",
    )
    object: str = Field(
        ...,
        description="OBJECT de INTENT_OBJECT_CANON (ej.: 'orden', 'cuenta', 'direccion', etc.)",
    )

    # Por simetría con el resto de tools:
    refs: Optional[Dict[str, Any]] = Field(default=None, exclude=True)

def _get_hint_impl( 
    *,
    intent: str,
    object: str,
    refs: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Implementación mínima de get_hint.
    No realiza cambios de negocio ni escritura en BBDD.

    El runtime interpretará la llamada (última tool ejecutada) y,
    en el reducer, generará las instrucciones oportunas en runtime_message
    o last_turn_indication.
    """
    logger.info(
        "get_hint invocada (solo señal, sin efectos de negocio)",
        extra={
            "topic": "tools.get_hint",
            "intent": intent,
            "object": object,
        },
    )

    # Payload "neutro" que tu reducer puede ignorar o usar como contexto adicional.
    return {
        "status": "hint_requested",
        "intent": intent,
        "object": object,
    }


def build_tools(ctx: Dict[str, Any] ) -> list[StructuredTool]:
    """
    Constructor estándar para este módulo de tools.
    Se integra en tu cargador dinámico de app.graph.tools_pkg.
    """
    tool = StructuredTool.from_function(
        func=_get_hint_impl,
        name="get_hint",
        args_schema=GetHintArgs,
        description=(
            "Solicita al runtime una pista sobre qué herramienta de ESCRITURA usar "
            "para la combinación actual de INTENT y OBJECT. "
            "No realiza cambios de negocio por sí misma."
        ),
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
                "allow": [],
                "forbid": [],  # p.ej. [["no_empresa_ctx"]]
                "policies": [],
                "aliases": [],
                "level": 1,
                "priority": 0,
                "write": True,
                "confirmation": "Runtime",
                "intent_object": "solicitar_ayuda:help_request",  
            },
    )
    return [tool]

 