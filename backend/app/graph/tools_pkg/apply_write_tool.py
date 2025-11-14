# app/graph/tools/system_tools.py
from __future__ import annotations

from typing import Any, Dict, Optional, Literal, List
from pydantic import BaseModel, Field, ConfigDict, AliasChoices, field_validator
from fastapi.encoders import jsonable_encoder
from langchain_core.tools import StructuredTool

# ----------------------------------------------------------------------------- 
# apply_write_tool: tool de SISTEMA para confirmar/cancelar/revisar una acción pendiente.
# - Siempre "read" (no ejecuta nada de negocio).
# - El plegado del resultado (actualizar flags/pending_info) lo hará post_tools_update.
# -----------------------------------------------------------------------------




def canon(x: Any) -> Any:
    """Normaliza a JSON-safe (datetime→ISO, UUID→str, sets→listas, pydantic→dict...)."""
    return jsonable_encoder(x)

def normalize_ask_spec_value(v: Any) -> Optional[List[str]]:
    """
    Normaliza ask_spec a List[str] o None.

    Admite:
      - None
      - str  (línea única o varias separadas por \n)
      - List[str] o lista mixta (se fuerza a str y se limpia)
    """
    if v is None:
        return None

    if isinstance(v, str):
        # Permitimos multilínea separada por saltos de línea
        parts = [p.strip() for p in v.split("\n") if p.strip()]
        return parts or None

    if isinstance(v, list):
        out: List[str] = []
        for item in v:
            if item is None:
                continue
            s = str(item).strip()
            if s:
                out.append(s)
        return out or None

    return None



class ApplyWriteToolArgs(BaseModel):
    """
    Argumentos de la tool 'apply_write_tool'.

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
    ask_spec: Optional[List[str]] = Field(
        default=None,
        description="Lista de strings 'campo=... | label=... | instrucciones=...'"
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
    decision: Literal["yes", "no", "revise", "confirm", "continue"],
    tool: Optional[str] = None,
    message: Optional[str] = None,
    args: Optional[Dict[str, Any]] = None,
    **kw: Any,  # ← aquí vendrán también ask_spec, _why, tool_call_id, etc.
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

    # Extraemos y normalizamos ask_spec desde kwargs (si viene)
    raw_ask_spec = kw.pop("ask_spec", None)
    ask_spec = normalize_ask_spec_value(raw_ask_spec)

    # --- NO / cancelación ---
    if d == "no":
        return {
            "status": "cancelled",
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
            "status": "confirmed",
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
    if d == "confirm":
        out: Dict[str, Any] = {
            "status": "confirm",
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
    if d == "continue":
        out = {
            "status": "continue",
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
    confirm = StructuredTool.from_function(
        name="apply_write_tool",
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
        func=_apply_write_tool_impl,
        args_schema=ApplyWriteToolArgs,
        tags=["system", "read"],
        metadata={"write": False, "domain": "system"},
    )
    return [confirm]
