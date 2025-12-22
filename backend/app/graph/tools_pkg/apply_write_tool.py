# app/graph/tools/system_tools.py
from __future__ import annotations

from typing import Any, Dict, Optional, Literal, List
from pydantic import BaseModel, Field, ConfigDict, AliasChoices, field_validator
from fastapi.encoders import jsonable_encoder
from langchain_core.tools import StructuredTool

# ----------------------------------------------------------------------------- 
# apply_write_tool: tool de SISTEMA para gestioinar el ciclo de vida de las 
# operaciones de escritura confirmar/cancelar/revisar una acción pendiente.
# - Siempre "read" (no ejecuta nada de negocio).
# - El plegado del resultado (actualizar flags/pending_info) lo hará post_tools_update.
# -----------------------------------------------------------------------------

def canon(x: Any) -> Any:
    """Normaliza a JSON-safe (datetime→ISO, UUID→str, sets→listas, pydantic→dict...)."""
    return jsonable_encoder(x)

def normalize_ask_spec_value(v: Any) -> Optional[str]:
    """
    Normaliza ask_spec a str o None.

    Admite:
      - None
      - str  (línea única o varias separadas por \n)
      - List[str] o lista mixta (se fuerza a str y se limpia)
    """
    if v is None:
        return None

    if isinstance(v, str):
        return v

    if isinstance(v, list):
        lines = "\n".join(str(x) for x in v)
        return lines or None

    return None


class ApplyWriteToolArgs(BaseModel):
    """
    Argumentos de la tool 'apply_write_tool'.

    decision: 'yes' | 'no' | 'revise' | 'ask_confirm' | 'continue'
      - yes     → confirma la propuesta vigente (si tool/args vienen, se confirman esos)
      - no      → cancela
      - revise  → actualiza tool/args y seguirá pidiendo confirmación
      - ask_confirm → solicita confirmación usuario
      - ask_cancel -> solicita confirmación de cancelación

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
    decision: Literal["yes", "no", "revise", "ask_confirm", "ask_cancel"] = Field(..., description="Tu decisión siguiendo las normas")
    tool: Optional[str] = Field(None, description="Nombre de la tool gestionada")
    message: Optional[str] = Field(None, description="Mensaje aclaratorio para el usuario, que emitirá el agente auxiliar.")
    args: Optional[Dict[str, Any]] = Field(None, description="Argumentos actualizados para la tool")
    ask_spec: Optional[str] = Field(
        default=None,
        description="String con los errores  'campo=... | label=... | instrucciones=...'\n"
    )
    model_config = ConfigDict(
        extra="allow",
        populate_by_name=True,   # permite usar 'why' como alias consistente
    
    )
    @field_validator("ask_spec", mode="before")
    @classmethod
    def _normalize_ask_spec(cls, v):
        return normalize_ask_spec_value(v)
    
from typing import Literal

def _apply_write_tool_impl(
    *,
    why: str,
    decision: Literal["yes", "no", "revise", "ask_confirm", "ask_cancel"],
    tool: Optional[str] = None,
    message: Optional[str] = None,
    args: Optional[Dict[str, Any]] = None,
    **kw: Any,  # ← aquí vendrán también ask_spec, _why, tool_call_id, etc.
) -> Dict[str, Any]:
    """
    Implementación pura: NO persiste ni toca estado.
    Devuelve un payload estable que 'post_tools_update' sabrá interpretar.

    Convenciones de salida (status):
      - "confirmed"  (cuando desde confirm_asked d == "yes")
      - "cancelled"  (cuando desde confirm_asked d == "no" o desde  canceel_asked d == "yes")
      - "revised"    (cuando d == "revise")
      - "confirm_asked"    (cuando d == "ask_confirm")   → mantener/pedir confirmación
      - "cancel_asked"   (cuando d == "ask_cancel")  → pedir confirmación de cancelación
    Siempre devolvemos 'why' para trazabilidad/post-procesado.
    """
    
    d = (decision or "").lower()

    # Extraemos y normalizamos ask_spec desde kwargs (si viene)
    raw_ask_spec = kw.pop("ask_spec", None)
    ask_spec = normalize_ask_spec_value(raw_ask_spec)

    # --- NO / cancelación ---
    if d == "no":
        return {
            "status": "cancelled_or_collecting" ,  # se decidirá en post_tools_update si es cancelled o collecting  
            "why": why or "",
        }

    # --- REVISE: volver a recoger info, quizá cambiando tool/args/ask_spec ---
    if d == "revise":
        # Antes exigías tool o args; ahora permitimos también solo ask_spec
        if not (
            (isinstance(tool, str) and tool)
            or (isinstance(args, dict) and args)
            or ask_spec  # ← nuevo: permite revisar solo refinando qué preguntar
        ):
            return {
                "status": "error",
                "reason": "revise_requires_tool_or_args_or_ask_spec",
                "why": why or "",
            }

        out: Dict[str, Any] = {
            "status": "revised",
            "why": why or "",
        }

        if isinstance(tool, str) and tool:
            out["tool"] = tool

        if isinstance(args, dict) and args:
            out["args"] = canon(args)  # mantenemos tu canon aquí

        if ask_spec:
            # Lista de strings "campo=... | label=... | instrucciones=..."
            out["ask_spec"] = ask_spec

        if message:
            out["message"] = message

        return out

    # --- YES: confirmado → tu lógica de siempre ---
    if d == "yes":
        out: Dict[str, Any] = {
            "status": "confirmed_or_cancelled",  # se decidirá en post_tools_update si es confirmed o cancelled
            "why": why or "",
        }
        if isinstance(tool, str) and tool:
            out["tool"] = tool
        if isinstance(args, dict) and args:
            out["args"] = canon(args)
        if message:
            out["message"] = message
        # En "yes" normalmente no tiene sentido devolver ask_spec
        return out
    


    # --- CONFIRM: seguir pidiendo confirmación explícita ---
    if d == "ask_confirm":
        out: Dict[str, Any] = {
            "status": "confirm_asked",
            "why": why or "",
        }
        if isinstance(tool, str) and tool:
            out["tool"] = tool
        if isinstance(args, dict) and args:
            out["args"] = canon(args)
        if ask_spec:
            out["ask_spec"] = ask_spec
        if message:
            out["message"] = message
        return out

    # --- CONTINUE: seguir flujo sin más cambios de intención ---
    if d == "ask_cancel":
        out = {
            "status": "cancel_asked",
            "why": why or "",
        }
        if isinstance(tool, str) and tool:
            out["tool"] = tool
        if isinstance(args, dict) and args:
            out["args"] = canon(args)
        if message:
            out["message"] = message
        # ask_spec normalmente no pinta en continue, pero si quisieras, podrías
        # también incluirla aquí.
        return out

    # --- Fallback: decisión desconocida ---
    return {
        "status": "error",
        "reason": f"unknown_decision:{decision}",
        "why": why or "",
    }


def build_tools(ctx: Dict[str, Any]) -> List[Any]:
    """
    Exporta 'apply_write_tool' como StructuredTool para el autoload de make_tools(...).

    Etiquetas:
      - tags: ["system", "read"] → nunca se considera 'write'
      - metadata.write = False
    """
    appwrt = StructuredTool.from_function(
        name="apply_write_tool",
        description=(
            "Uasala para gestionar el ciclo de vida de la orden de escritura en curso. Partiendoo del estado actual y la decisión que aportes,"
            "la herramienta define los pasos siguientes a realizar. Las decisiones posibles son:"
            "yes'|'no' , que reflejan la decisión del usuario cuando se le pide confirmación para realizar la acción, o para cancelar la acción."
            "'revise': cuando aún no se dispone de toda la información requerida para realizar la acción"
            "'ask_confirm': cuando debe solicitarse al agente auxiliar que pida confirmación para ejecutar la acción"
            "'ask_cancel': cuando debe solicitarse al agente auxiliar que pida confirmación para cancelar la acción"
            "Debes incluir siempre los parámetros tool (tool gestionada) y arg (argumentos de invocación)"  
            "Cuando te lo indiquen las políticas debes generar incluir también el mensaje que el agente auxilliar debe comunicar, en message"
            "Incluye siempre why, siguiendo las normas generales"
        ),
        func=_apply_write_tool_impl,
        args_schema=ApplyWriteToolArgs,
        tags=["system", "read"],
        metadata={"write": False, "domain": "system"},
    )
    return [appwrt]
