# app/graph/nodes/post_tools_update_node.py
from __future__ import annotations
import json

"""
post_tools_update_node

Nodo responsable de:
- Trasladar el resultado de herramientas (especialmente confirm_tool) en el estado (flags/refs).
- Inyectar tool calls “pendientes” ya confirmadas para su ejecución inmediata.
- Mantener un “fast path” cuando la llamada a tools se produjo en este mismo turno (had_tool_messages),
  y un “fallback scan” cuando hay ToolMessages posteriores al último AIMessage.

Convenciones de estado:
- refs["pending_info"] puede ser:
  • None → no hay propuesta pendiente
  • {"stage": "confirm", "tool": <str>, "args": <dict>} → hay propuesta de WRITE lista para confirmar
  • {"hint": "..."} o {"ask_spec": {...}} → ayudas al LLM

- flags relevantes:
  • "needs_confirmation" → el LLM debe pedir/gestionar confirmación de una propuesta WRITE en pending_info
  • "needs_params"       → faltan argumentos; el LLM debe preguntar campos (usar ask_spec si existe)
  • "needs_proposal"     → el LLM debe emitir confirm_tool(decision="revise", tool, args) con una propuesta
  • "confirmed"          → (no se usa aquí para lógica de ejecución; se limpia al consumir)

Entradas:
- state["meta"]["last_tool"]["had_tool_messages"]: bool, indica que en este mismo turno se ejecutó al menos una tool.
- state["meta"]["last_tool"]["last_tool_name"], 
  state["meta"]["last_tool"]["last_tool_payload"], 
  state["meta"]["last_tool"]["last_tool_status"]: últimos metadatos de tool.
- state["messages"]: historial; se usa en el fallback para escanear ToolMessages tras el último AIMessage.

Salidas:
- Devuelve delta con:
  • "flags", "refs" actualizados
  • "pending_tool_calls": lista de tool_calls a inyectar para ejecución (si procede)
"""

from typing import Dict, Any, List, Optional, Tuple
from uuid import uuid4
import logging
from datetime import datetime

from langchain_core.messages import AIMessage, ToolMessage, BaseMessage

from app.graph.state_types import LGState
from app.graph.post_tools_handlers import POST_TOOL_HANDLERS, _payload_dict
from app.graph.confirm_flow import get_pending, canon
from copy import deepcopy
from app.utils.logger import logger      
 


def _inject_confirmed_tool(tool: str, args: Dict[str, Any],why) -> List[Dict[str, Any]]:
    logger.debug(f"Injecting confirmed tool call: {tool} with args {args}")
    return [{
        "type": "tool",
        "name": tool,
        "id": f"call_{uuid4().hex[:8]}",
        "args": canon(deepcopy(args)),
        #"why": why
    }]


def _clean_flags_after_confirm(flags: List[str]) -> List[str]:
    """Limpia flags de confirmación/parametrización tras confirmar o cancelar."""
    return [f for f in flags if f not in ("confirmed", "needs_confirmation", "needs_params", "needs_proposal","decision_analysis")]


def _capture_indication_from_payload(payload: Dict[str, Any], refs: Dict[str, Any], tool_name: str):
    """Si el payload trae 'message', lo persistimos para el siguiente turno."""
    if isinstance(payload, dict) and payload.get("message"):
        refs["last_turn_indication"] = {
            "text": str(payload["message"]).strip(),
            "from_tool": tool_name,
            "ts": datetime.utcnow().isoformat(),
        }


def _clear_last_turn_indication(refs: Dict[str, Any]) -> Dict[str, Any]:
    """Pone a None la indicación del turno anterior si existe."""
    refs_copy = deepcopy(refs)
    if isinstance(refs, dict) and refs.get("last_turn_indication") is not None:
        refs_copy = dict(refs_copy)
        refs_copy["last_turn_indication"] = None
    return refs_copy


def _ensure_pending_info_dict(refs: Dict[str, Any]) -> Dict[str, Any]:
    """
    Garantiza que refs['pending_info'] exista y sea dict (no None) antes de mutarlo.
    """
    
    if not isinstance(refs, dict):
        return {}
    if not isinstance(refs.get("pending_info"), dict):
        refs["pending_info"] = {}
    return refs


def _handle_generic_tool_error(
    tool_name: str,
    payload: Optional[Dict[str, Any]],
    flags: List[str],
    refs: Dict[str, Any],
) -> Tuple[List[str], Dict[str, Any]]:
    """
    Mapea de forma genérica un status='error' de cualquier tool a flags/hints/ask_spec.
    - Sin particularidades por herramienta.
    - No añade argumentos; solo orienta el siguiente paso del LLM.
    """
    p = payload or {}
    # Asegurar estructura de trabajo en refs
    refs = dict(refs or {})
    _ensure_pending_info_dict(refs)

    # Mensaje de ayuda (si lo hay)
    msg = p.get("message")
    if isinstance(msg, str) and msg.strip():
        refs["pending_info"]["hint"] = msg.strip()
    else:
        # Mantener hint previo si ya existe; si no, crear uno genérico
        if not refs["pending_info"].get("hint"):
            refs["pending_info"]["hint"] = "La operación no pudo completarse. Aporta los datos que faltan o propon otra ejecución."

    # ask_spec / missing_fields orientan hacia needs_params
    ask_spec = p.get("ask_spec")
    missing_fields = p.get("missing_fields")

    has_missing = isinstance(missing_fields, list) and len(missing_fields) > 0
    has_ask = isinstance(ask_spec, dict) and len(ask_spec) > 0

    if has_ask:
        refs["pending_info"]["ask_spec"] = ask_spec
    if has_missing:
        refs["pending_info"]["missing_fields"] = missing_fields

    if has_ask or has_missing or p.get("needs_update"):
        # Necesitamos pedir datos
        flags = [f for f in flags if f != "needs_proposal"]
        if "needs_params" not in flags:
            flags.append("needs_params")
    else:
        # No hay guía estructurada → pedir nueva propuesta
        flags = [f for f in flags if f != "needs_params"]
        if "needs_proposal" not in flags:
            flags.append("needs_proposal")

    return flags, refs


def _exta_tool(
    state: LGState,
    name: str,
    flags: List[str],
    refs: Dict[str, Any],
    payload: Dict[str, Any],
    pending_tool_calls: List[Dict[str, Any]],
) -> tuple[List[str], Dict[str, Any], List[Dict[str, Any]]]:
    """
    Manejo genérico de otras tools sin particularizar por tipo de herramienta:
    No añade/normaliza argumentos según 'tool'; se limita a:
      - needs_more_data  -> pasa a collecting en pending_info
      - ok,error,alredy_current: limpiar pending info y flags
      - require_confirmation: 
    """
    p = get_pending(state) or {}
    st = (payload or {}).get("status")
    tool = (payload or {}).get("tool") or p.get("tool")
    args = (payload or {}).get("args") or p.get("args")

    if st == "needs_more_data":
        refs["pending_info"] = {
             "stage": "collecting",
             "tool": tool,
             "args": canon(deepcopy(args)),
        }
    elif st in ["ok","error","already_current"]:
        refs["pending_info"] = None
        flags = _clean_flags_after_confirm(flags)
        
    elif st == "require_confirmation":
        refs["pending_info"] = {
             "stage": "confirm",
             "tool": tool,
             "args": canon(deepcopy(args)),
      
        }
        if "needs_confirmation" in flags:
            flags.append("needs_confirmation")

    try:
        _capture_indication_from_payload(payload, refs, name)
    except Exception:
        logger.exception("[post_tools_update][fast] capture indication failed for %s", name)

    return flags, refs, pending_tool_calls



def _pt_confirm_tool(
    state: LGState,
    name: str,
    flags: List[str],
    refs: Dict[str, Any],
    payload: Dict[str, Any],
    pending_tool_calls: List[Dict[str, Any]],
    message: str="",
) -> tuple[List[str], Dict[str, Any], List[Dict[str, Any]]]:
    """
    Manejo genérico de confirm_tool SIN particularidades por tipo de herramienta.
    No añade/normaliza argumentos según 'tool'; se limita a:
      - confirmed  -> inyectar tool_call
      - revised    -> guardar en pending_info y pedir confirmación
      - cancelled  -> limpiar pending_info y flags de confirmación
    """
    p = get_pending(state) or {}
    st = (payload or {}).get("status")
    tool = (payload or {}).get("tool") or p.get("tool")
    args = (payload or {}).get("args") or p.get("args")
    #logger.info("PT_CONFIRM_TOOL: payload=%s tool=%s args=%s",payload,tool,args)
    why =  (payload or {}).get("why") or p.get("why")
    if st == "confirmed":
        pending_tool_calls = _inject_confirmed_tool(tool, args,why)
        logger.info("post_tools_update: confirmed with explicit proposal %s %s", tool, args)
        refs["pending_info"] = None
        flags = _clean_flags_after_confirm(flags)
            
    elif st == "revised":
        refs["pending_info"] = {
             "stage": "collecting",
             "tool": tool,
             "args": canon(deepcopy(args)),
             "why":why
        }
        if message:
            refs["pending_info"]["message"] = message
    elif st == "cancelled":
        refs["pending_info"] = None
        flags = _clean_flags_after_confirm(flags)


    elif st == "continue":
        refs["pending_info"] = {
             "stage": "continue",
             "tool": tool,
             "args": canon(deepcopy(args)),
             "why":why
      
        }
        if message:
            refs["pending_info"]["message"] = message
        if not "needs_confirmation" in flags:
            flags.append("needs_confirmation")


    elif st == "confirm":
        refs["pending_info"] = {
             "stage": "confirm",
             "tool": tool,
             "args": canon(deepcopy(args)),
             "why":why
      
        }
        if message:
            refs["pending_info"]["message"] = message
        if not "needs_confirmation" in flags:
            flags.append("needs_confirmation")
    elif st == "error":
        refs["pending_info"] = None
        flags = _clean_flags_after_confirm(flags)


    try:
        _capture_indication_from_payload(payload, refs, name)
    except Exception:
        logger.exception("[post_tools_update][fast] capture indication failed for %s", name)

    return flags, refs, pending_tool_calls


def post_tools_update_node(state: LGState) -> Dict[str, Any]:
    
    # Copias mutables del estado
    flags: List[str] = list(state.get("flags") or [])
    refs: Dict[str, Any] = dict(state.get("refs") or {})
    pending_tool_calls: List[Dict[str, Any]] = []

    # ============================== FAST PATH: had_tool_messages==================================
    ltd = state.get("meta", {}).get("last_tool", {})
    if ltd.get("had_tool_messages"):
        name = (ltd.get("last_tool_name") or "")
        payload2 = deepcopy(ltd.get("last_tool_payload", {}))
        payload = _payload_dict(ltd.get("last_tool_payload", {}))
        safe_payload = payload2   
       # safe_payload = json.loads(json.dumps(payload, default=str))
        logger.info(
            "[post_tools_update][fast] name=%s status=%s BEFORE flags=%s refs=%s,PAYLOAD:%s",
            name, (payload or {}).get("status"), flags, list(refs.keys()),safe_payload)
        

        if name == "confirm_tool":
            flags, refs, pending_tool_calls = _pt_confirm_tool(
                state=state,
                name=name,
                flags=flags,
                refs=refs,
                payload=payload,
                pending_tool_calls=pending_tool_calls,
            )
        else:
            # Handler opcional por herramienta (si está registrado externamente)
            handler = POST_TOOL_HANDLERS.get(name)
            if handler:
                try:
                    res = handler(payload, flags, refs) or {}
                    flags = list(res.get("flags", flags) or flags)
                    new_refs = res.get("refs")
                    if isinstance(new_refs, dict):
                        refs.update(new_refs)
                    ptc = res.get("pending_tool_calls")
                    if isinstance(ptc, list) and ptc:
                        pending_tool_calls = ptc
                except Exception as e:
                    logger.exception("[post_tools_update][fast] handler error for %s: %s", name, e)
            else:
                # Mapeo genérico de errores si no hay handler específico
                if isinstance(payload, dict) and payload.get("status") == "error":
                    try:
                        flags, refs = _handle_generic_tool_error(name, payload, flags, refs)
                    except Exception:
                        logger.exception("[post_tools_update][fast] generic error mapping failed for %s", name)

            
            # Capturar indicación genérica si la tool devolvió 'message'
            try:
                _capture_indication_from_payload(payload, refs, name)
            except Exception:
                logger.exception("[post_tools_update][fast] capture indication failed for %s", name)

            flags, refs, pending_tool_calls = _exta_tool(
                state=state,
                name=name,
                flags=flags,
                refs=refs,
                payload=payload,
                pending_tool_calls=pending_tool_calls)

        refs = _clear_last_turn_indication(refs)
        delta: Dict[str, Any] = {"flags": flags, "refs": refs, "meta": {"last_tool": {}}}
        if pending_tool_calls:
            delta["pending_tool_calls"] = pending_tool_calls

        logger.info(
            "[post_tools_update][fast] AFTER flags=%s refs=%s pending_tool_calls=%d",
            delta["flags"], list(delta["refs"].keys()), len(pending_tool_calls)
        )
        return delta

    # ============================== FALLBACK SCAN ===============================
    msgs: List[BaseMessage] = state.get("messages", [])
    if not msgs:
        if refs.get("last_turn_indication") is not None:
            return {"refs": _clear_last_turn_indication(refs)}
        return {}

    last_ai_idx: Optional[int] = None
    for i in range(len(msgs) - 1, -1, -1):
        if isinstance(msgs[i], AIMessage):
            last_ai_idx = i
            break
    if last_ai_idx is None:
        if refs.get("last_turn_indication") is not None:
            return {"refs": _clear_last_turn_indication(refs)}
        return {}

    tool_msgs: List[ToolMessage] = [m for m in msgs[last_ai_idx + 1:] if isinstance(m, ToolMessage)]
    if not tool_msgs:
        if refs.get("last_turn_indication") is not None:
            return {"refs": _clear_last_turn_indication(refs)}
        return {}

    logger.info(
        "[post_tools_update][scan] BEFORE flags=%s refs=%s tools=%d",
        flags, list(refs.keys()), len(tool_msgs)
    )

    for tm in tool_msgs:
        name = getattr(tm, "name", None) or ""
        payload = _payload_dict(tm.content)
        if not isinstance(payload, dict):
            continue

        if name == "confirm_tool":
            
            flags, refs, ptc = _pt_confirm_tool(
                state=state,
                name=name,
                flags=flags,
                refs=refs,
                payload=payload,
                pending_tool_calls=pending_tool_calls,
            )
            if isinstance(ptc, list) and ptc:
                pending_tool_calls = [ptc]
            
        else:
            handler = POST_TOOL_HANDLERS.get(name)
            if handler:
                try:
                    res = handler(payload, flags, refs) or {}
                    flags = list(res.get("flags", flags) or flags)
                    new_refs = res.get("refs")
                    if isinstance(new_refs, dict):
                        refs.update(new_refs)
                    ptc = res.get("pending_tool_calls")
                    if isinstance(ptc, list) and ptc:
                        pending_tool_calls = ptc
                except Exception as e:
                    logger.exception("[post_tools_update][scan] handler error for %s: %s", name, e)
            else:
                if payload.get("status") == "error":
                    try:
                        flags, refs = _handle_generic_tool_error(name, payload, flags, refs)
                    except Exception:
                        logger.exception("[post_tools_update][scan] generic error mapping failed for %s", name)

            flags, refs, pending_tool_calls = _exta_tool(
                state=state,
                name=name,
                flags=flags,
                refs=refs,
                payload=payload,
                pending_tool_calls=pending_tool_calls)
            try:
                _capture_indication_from_payload(payload, refs, name)
            except Exception:
                logger.exception("[post_tools_update][scan] capture indication failed for %s", name)

    # Salida final del fallback
    refs = _clear_last_turn_indication(refs)
    delta: Dict[str, Any] = {"flags": flags, "refs": refs}
    if pending_tool_calls:
        delta["pending_tool_calls"] = pending_tool_calls

    logger.info(
        "[post_tools_update][fallback] AFTER flags=%s refs=%s pending_tool_calls=%d",
        delta["flags"], list(delta["refs"].keys()), len(pending_tool_calls)
    )
    return delta
