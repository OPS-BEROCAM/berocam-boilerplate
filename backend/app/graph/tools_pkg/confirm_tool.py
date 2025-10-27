# app/graph/tools/system_tools.py
from __future__ import annotations

from typing import Any, Dict, Optional, Literal, List
from pydantic import BaseModel, Field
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
    decision: 'yes' | 'no' | 'revise'
      - yes    → confirma la propuesta vigente (si tool/args difieren, post_tools_update lo tratará como 'revise')
      - no     → cancela
      - revise → actualiza tool/args y seguirá pidiendo confirmación
      - confirm -> 
      - continue
    tool: opcional; si se indica, sobrescribe/ajusta la tool pendiente
    args: opcional; si se indican, sobrescriben/ajustan los argumentos pendientes
    """
    decision: Literal["yes", "no", "revise","confirm","continue"] = Field(..., description="Decisión del usuario")
    tool: Optional[str] = Field(None, description="(Opcional) Nombre de la tool que se confirma/revisa")
    message: Optional[str] = Field(None, description="(Opcional) Mensaje aclaratorio para el usuario")
    args: Optional[Dict[str, Any]] = Field(None, description="(Opcional) Argumentos actualizados para la tool")


from typing import Optional, Dict, Any, Literal

def _confirm_tool_impl(
    *, 
    decision: Literal["yes", "no", "revise","confirm","continue"],
    tool: Optional[str] = None,
    message: Optional[str] =None,
    args: Optional[Dict[str, Any]] = None
    
) -> Dict[str, Any]:
    """
    Implementación pura: NO persiste ni toca estado.
    Devuelve un payload estable que 'post_tools_update' sabrá interpretar.

    Convenciones:
    - "revise" requiere siempre tool+args -> {"status":"revised", "tool":..., "args":...}
    - "yes":
        * Si vienen tool+args -> {"status":"confirmed", "tool":..., "args":...}
        * Si NO vienen -> {"status":"confirmed"} (post_tools_update usará pending_info,
          y si no hay pending, lo degradará a needs_proposal)
    - "no" -> {"status":"cancelled"}
     "confirm" requiere siempre tool + args -> {"}
    """
    d = (decision or "").lower()

    if d == "no":
        return {"status": "cancelled"}

    if d == "revise":
        if not (isinstance(tool, str) and tool and isinstance(args, dict) and args):
            return {"status": "error", "reason": "revise_requires_tool_and_args"}
        return {"status": "revised", "tool": tool, "args": canon(args)}

    if d == "yes":
        out = {"status": "confirmed"}
        if isinstance(tool, str) and tool:
            out["tool"] = tool
        if isinstance(args, dict) and args:
            out["args"] = canon(args)
        return out
    
    if d == "confirm":
       return {"status": "confirm", "tool": tool, "args": canon(args),"message":message or None}    
    
    if d == "continue":
       return {"status": "continue", "tool": tool, "args": canon(args),"message":message or None}    
        

    return {"status": "error", "reason": "unknown_decision"}



def build_tools(ctx: Dict[str, Any]) -> List[Any]:
    """
    Exporte 'confirm_tool' como StructuredTool para el autoload de make_tools(...).
    Etiquetas:
      - tags: ["system", "read"] → nunca se considera 'write'
      - metadata.write = False
    """
    confirm = StructuredTool.from_function(
        name="confirm_tool",
        description=(
            "Confirma, cancela o revisa la última acción de ESCRITURA pendiente. "
            "Usa decision='yes'|'no'|'revise'|'confirm'. Con 'revise' puedes incluir tool y/o args."
        ),
        func=_confirm_tool_impl,
        args_schema=ConfirmToolArgs,
        tags=["system", "read"],
        metadata={"write": False, "domain": "system"},
    )
    return [confirm]
