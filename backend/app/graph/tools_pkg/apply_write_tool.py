# app/graph/tools/system_tools.py
from __future__ import annotations

from typing import Any, Dict, Optional, Literal, List
from pydantic import BaseModel, Field, ConfigDict, AliasChoices, field_validator
from fastapi.encoders import jsonable_encoder
from langchain_core.tools import StructuredTool

# ----------------------------------------------------------------------------- 
# apply_write_tool: tool de SISTEMA para gestionar el ciclo de vida de las
# operaciones de escritura (confirmar/cancelar/revisar una acción pendiente).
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

    decision: 'yes' | 'no' | 'revise' | 'ask_confirm' | 'ask_cancel' | 'ask_acceptance'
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
    decision: Literal["yes", "no", "revise", "ask_confirm", "ask_cancel", "ask_acceptance"] = Field(
        ..., description="Tu decisión siguiendo las normas"
    )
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
    decision: Literal["yes", "no", "revise", "ask_confirm", "ask_cancel", "ask_acceptance"],
    tool: Optional[str] = None,
    message: Optional[str] = None,
    args: Optional[Dict[str, Any]] = None,
    **kw: Any,  # ← aquí vendrán también ask_spec, _why, tool_call_id, etc.
) -> Dict[str, Any]:
    """
    Implementación pura: NO persiste ni toca estado.
    Devuelve un payload estable que 'post_tools_update' sabrá interpretar.

    Convenciones de salida (status):
      - "confirmed_or_cancelled_or_confirm_acceptance" → d == "yes"; post_tools_update decide si se confirma o cancela op pide aceptación
      - "cancelled_or_collecting_or_cancel_asked" → d == "no"; se resolverá según el stage actual.
      - "revised" → d == "revise"; se actualiza la propuesta (tool/args/ask_spec) y se sigue recopilando.
      - "confirm_asked" → d == "ask_confirm"; pedir confirmación al usuario.
      - "cancel_asked" → d == "ask_cancel"; pedir confirmación explícita de cancelación.
      - "acceptance_asked" → d == "ask_acceptance"; volver a pedir aceptación sin salir de confirm_acceptance.
      - "error" → decisión desconocida o revise sin datos suficientes.
    Siempre devolvemos 'why' para trazabilidad/post-procesado.
    """
    
    d = (decision or "").lower()

    # Extraemos y normalizamos ask_spec desde kwargs (si viene)
    raw_ask_spec = kw.pop("ask_spec", None)
    ask_spec = normalize_ask_spec_value(raw_ask_spec)

    # --- NO: La decisión puede derivar en distintos estados según el stage, se decidirá en post_tool'
    if d == "no":
        return {
            "status": "cancelled_or_collecting_or_cancel_asked" ,  # se decidirá en post_tools_update si es cancelled o collecting  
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
            out["args"] = canon(args)  # mantenemos tu canon aquíconfirm_asked

        if ask_spec:
            # Lista de strings "campo=... | label=... | instrucciones=..."
            out["ask_spec"] = ask_spec

        if message:
            out["message"] = message

        return out

    # --- YES: confirmado, significa distintas cosas según estado de partida. Decidimos en post tools ---  
    if d == "yes":
        out: Dict[str, Any] = {
            "status": "confirmed_or_cancelled_or_confirm_acceptance",  # se decidirá en post_tools_update si es confirmed o cancelled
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

    # --- ACCEPTANCE: seguir pidiendo aceptación explícita ---
    if d == "ask_acceptance":
        out: Dict[str, Any] = {
            "status": "acceptance_asked",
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
        description="""
Gestiona el ciclo de vida de una orden de escritura sin ejecutar negocio.
Usa la decisión para indicar el siguiente paso:
- yes: confirma la propuesta vigente (o la que pases en tool/args).
- no: cancela la propuesta o vuelve a recopilar datos, según el estado previo.
- revise: actualiza tool/args y/o ask_spec y continúa el flujo de recogida.
- ask_confirm: pide al agente auxiliar que solicite confirmación de ejecución.
- ask_cancel: pide confirmación explícita para cancelar.
- ask_acceptance: vuelve a pedir aceptación sin salir del flujo de aceptación.
Campos opcionales: tool/args/ask_spec/message; solo inclúyelos cuando aporten cambios.
Campo obligatorio: why (INTENT=<...> | OBJECT=<...> | REASON=<...>).
Tags: system, read (nunca ejecuta escritura directa).
        """,
        func=_apply_write_tool_impl,
        args_schema=ApplyWriteToolArgs,
        tags=["system", "read"],
        metadata={"write": False, "domain": "system"},
    )
    return [appwrt]
