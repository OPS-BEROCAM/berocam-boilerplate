# app/graph/tools/system_tools.py
from __future__ import annotations

from typing import Any, Dict, Optional, Literal, List
from pydantic import BaseModel, Field, ConfigDict, AliasChoices
from fastapi.encoders import jsonable_encoder
from langchain_core.tools import StructuredTool

# ----------------------------------------------------------------------------- 
# confirm_tool: tool de SISTEMA para confirmar/cancelar/revisar una acción pendiente.
# - Siempre "read" (no ejecuta nada de negocio).
# - El plegado del resultado (actualizar flags/pending_info) lo hará post_tools_update.
# -----------------------------------------------------------------------------

def canon(x: Any) -> Any:
    """Normaliza a JSON-safe (datetime→ISO, UUID→str, sets→listas, pydantic→dict...)."""
    return jsonable_encoder(x)

class ConfirmToolArgs(BaseModel):
    """
    Argumentos de la tool 'confirm_tool'.

    decision: 'yes' | 'no' | 'revise' | 'confirm' | 'continue'
      - yes     → confirma la propuesta vigente (si tool/args vienen, se confirman esos)
      - no      → cancela
      - revise  → actualiza tool/args y seguirá pidiendo confirmación
      - confirm → solicita/ratifica confirmación explícita (mantiene stage de confirmación)
      - continue→ continuar el flujo (mantiene/actualiza contexto si procede)

    tool: opcional; si se indica, sobrescribe/ajusta la tool pendiente
    args: opcional; si se indican, sobrescriben/ajustan los argumentos pendientes
    message: opcional; texto aclaratorio
    why: obligatorio; motivo humano en formato: 
         INTENT=<crear|actualizar|consultar|eliminar|error[ @tool?]> | OBJECT=<...> | REASON=<breve>
    """
    # IMPORTANTE: el campo se llama EXACTAMENTE 'why' al serializar/exportar el esquema.
    # Aceptamos también '_why' en entrada (validation_alias), pero exportamos como 'why'.
    why: str = Field(
        ...,
        min_length=1,
        alias="why",
        validation_alias=AliasChoices("why", "_why"),
        description="Motivo humano breve. Formato: INTENT=<...> | OBJECT=<...> | REASON=<...>"
    )
    decision: Literal["yes", "no", "revise", "confirm", "continue"] = Field(..., description="Tu decisión siguiendo las normas")
    tool: Optional[str] = Field(None, description="Nombre de la tool gestionada")
    message: Optional[str] = Field(None, description="Mensaje aclaratorio para el usuario, que emitirá el agente auxiliar.")
    args: Optional[Dict[str, Any]] = Field(None, description="Argumentos actualizados para la tool")

    model_config = ConfigDict(
        extra="allow",
        populate_by_name=True,   # permite usar 'why' como alias consistente
    )

def _confirm_tool_impl(
    *,
    why: str,
    decision: Literal["yes", "no", "revise", "confirm", "continue"],
    tool: Optional[str] = None,
    message: Optional[str] = None,
    args: Optional[Dict[str, Any]] = None,
    **kw: Any,  # ← absorbe _why/tool_call/etc.
) -> Dict[str, Any]:
    """
    Implementación pura: NO persiste ni toca estado.
    Devuelve un payload estable que 'post_tools_update' sabrá interpretar.

    Convenciones de salida (status):
      - "confirmed"  (cuando d == "yes")
      - "cancelled"  (cuando d == "no")
      - "revised"    (cuando d == "revise")
      - "confirm"    (cuando d == "confirm")   → mantener/pedir confirmación
      - "continue"   (cuando d == "continue")  → continuar flujo

    Siempre devolvemos 'why' para trazabilidad/post-procesado.
    """
    d = (decision or "").lower()

    if d == "no":
        return {"status": "cancelled", "why": why or ""}

    if d == "revise":
        # ➜ Acepta tool y/o args (coherente con la doc y tu uso)
        if not ( (isinstance(tool, str) and tool) or (isinstance(args, dict) and args) ):
            return {"status": "error", "reason": "revise_requires_tool_or_args", "why": why or ""}
        out: Dict[str, Any] = {"status": "revised", "why": why or ""}
        if isinstance(tool, str) and tool:
            out["tool"] = tool
        if isinstance(args, dict) and args:
            out["args"] = canon(args)
        if message:
            out["message"] = message
        return out

    if d == "yes":
        out: Dict[str, Any] = {"status": "confirmed", "why": why or ""}
        if isinstance(tool, str) and tool:
            out["tool"] = tool
        if isinstance(args, dict) and args:
            out["args"] = canon(args)
        if message:
            out["message"] = message
        return out

    if d == "confirm":
        # ➜ Si vienen tool/args, los propagamos; si no, dejamos que post_tools_update use pending_info.
        out: Dict[str, Any] = {"status": "confirm", "why": why or ""}
        if isinstance(tool, str) and tool:
            out["tool"] = tool
        if isinstance(args, dict) and args:
            out["args"] = canon(args)
        if message:
            out["message"] = message
        return out

    if d == "continue":
        out: Dict[str, Any] = {"status": "continue", "why": why or ""}
        if isinstance(tool, str) and tool:
            out["tool"] = tool
        if isinstance(args, dict) and args:
            out["args"] = canon(args)
        if message:
            out["message"] = message
        return out

    return {"status": "error", "reason": "unknown_decision", "why": why or ""}

def build_tools(ctx: Dict[str, Any]) -> List[Any]:
    """
    Exporta 'confirm_tool' como StructuredTool para el autoload de make_tools(...).

    Etiquetas:
      - tags: ["system", "read"] → nunca se considera 'write'
      - metadata.write = False
    """
    confirm = StructuredTool.from_function(
        name="confirm_tool",
        description=(
            "Uasala para gestionar el ciclo de vida de la orden de escritura en curso. Partiendoo del estado actual y la decisión que aportes,"
            "la herramienta define los pasos siguientes a realizar. Las decisiones posibles son:"
            "yes'|'no' , que reflejan la decisión del usuario cuando se le pide confirmación para realizar la acción"
            "'revise': cuando aún no se dispone de toda la información requerida para realizar la acción"
            "'confirm': cuando debe solicitarse al agente auxiliar que pida confirmación para ejecutar la acción"
            "'continue' : cuando debe solicitarse al agente auxiliar que se preegunte al usuario si debe continuar la acción"
            "Debes incluir siempre los parámetros tool (tool gestionada) y arg (argumentos de invocación)"  
            "Cuando te lo indiquen las políticas debes generar incluir también el mensaje que el agente auxilliar debe comunicar, en message"
            "Incluye siempre why, siguiendo las normas generales"
        ),
        func=_confirm_tool_impl,
        args_schema=ConfirmToolArgs,
        tags=["system", "read"],
        metadata={"write": False, "domain": "system"},
    )
    return [confirm]
