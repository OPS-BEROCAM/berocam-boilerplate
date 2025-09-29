# app/graph/tools/system_tools.py
from __future__ import annotations

from typing import Any, Dict, Optional, List, Literal
from pydantic import BaseModel, Field
from fastapi.encoders import jsonable_encoder
from langchain_core.tools import StructuredTool

# ---------------------------------------------------------------------
# Util
# ---------------------------------------------------------------------
def canon(x: Any) -> Any:
    """Normaliza a JSON-safe (datetime→ISO, UUID→str, sets→listas, pydantic→dict...)."""
    return jsonable_encoder(x)

# ---------------------------------------------------------------------
# confirm_tool (ya lo tenías)
# ---------------------------------------------------------------------
class ConfirmToolArgs(BaseModel):
    decision: Literal["yes", "no", "revise"] = Field(..., description="Decisión del usuario")
    tool: Optional[str] = Field(None, description="(Opcional) Nombre de la tool que se confirma/revisa")
    args: Optional[Dict[str, Any]] = Field(None, description="(Opcional) Argumentos actualizados para la tool")

def _confirm_tool_impl(*, decision: Literal["yes","no","revise"],
                       tool: Optional[str] = None,
                       args: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    print(f"[confirm_tool] decision={decision} tool={tool} args={canon(args)}")
    if decision == "no":
        out = {"status": "cancelled"}
    elif decision == "revise":
        out = {"status": "revised"}
    else:
        out = {"status": "confirmed"}
    if tool is not None:
        out["tool"] = tool
    if args is not None:
        out["args"] = canon(args)
    return out

# ---------------------------------------------------------------------
# no_tools_signal: tool SINTÉTICA DE SISTEMA (siempre permitida)
# - Siempre "read" (no escribe nada).
# - Sirve para informar explícitamente al LLM de que no hay herramientas
#   disponibles/permitidas y debe responder sin usarlas.
# - El plegado/efecto real lo hará tu post_tools_update / siguiente LLM step.
# ---------------------------------------------------------------------
class NoToolsSignalArgs(BaseModel):
    reason: Literal["blocked", "unavailable", "not_allowed"] = Field(
        ..., description="Motivo por el que no se ejecutan tools"
    )
    blocked: Optional[List[str]] = Field(
        default=None, description="(Opcional) Lista de tools que fueron bloqueadas"
    )
    hint: Optional[str] = Field(
        default=None,
        description="(Opcional) Instrucción breve para guiar la respuesta sin tools",
    )

def _no_tools_signal_impl(*, reason: str,
                          blocked: Optional[List[str]] = None,
                          hint: Optional[str] = None) -> Dict[str, Any]:
    """
    Implementación pura: NO persiste ni toca estado.
    Devuelve un payload estable que el LLM puede usar como señal.
    """
    payload = {
        "status": "ok",
        "kind": "signal_no_tools",
        "reason": reason,
        "blocked_tools": blocked or [],
        "hint": hint or (
            "No utilices herramientas. Responde al usuario con la información disponible "
            "o solicita únicamente los datos imprescindibles."
        ),
    }
    print(f"[no_tools_signal] {payload}")
    return payload

def build_tools(ctx: Dict[str, Any]) -> List[Any]:
    """
    Exporta tools de sistema como StructuredTool para el autoload.
    Etiquetas:
      - tags: ["system", "read"] → nunca se considera 'write'
      - metadata.write = False
    """
    confirm = StructuredTool.from_function(
        name="confirm_tool",
        description=(
            "Confirma, cancela o revisa la última acción de ESCRITURA pendiente. "
            "Usa decision='yes'|'no'|'revise'. Con 'revise' puedes incluir tool y/o args."
        ),
        func=_confirm_tool_impl,
        args_schema=ConfirmToolArgs,
        tags=["system", "read"],
        metadata={"write": False, "domain": "system"},
    )

    no_tools_signal = StructuredTool.from_function(
        name="no_tools_signal",
        description=(
            "Señal interna para el LLM cuando no hay herramientas disponibles o han sido bloqueadas. "
            "No ejecuta negocio; guía al modelo a responder sin tools."
        ),
        func=_no_tools_signal_impl,
        args_schema=NoToolsSignalArgs,
        tags=["system", "read"],
        metadata={"write": False, "domain": "system", "always_allowed": True},  # sugerencia
    )

    return [confirm, no_tools_signal]
