# app/graph/nodes/post_tools_update_node.py
from __future__ import annotations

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

from typing import Dict, Any, List, Optional
from uuid import uuid4
import logging
from datetime import datetime

from langchain_core.messages import AIMessage, ToolMessage, BaseMessage

from app.graph.state_types import LGState
from app.graph.post_tools_handlers import POST_TOOL_HANDLERS, _payload_dict
from app.graph.confirm_flow import get_pending, canon

logger = logging.getLogger(__name__)


# ============================== Utilidades genéricas ==============================

def _inject_confirmed_tool(tool: str, args: Dict[str, Any]) -> List[Dict[str, Any]]:
    logger.debug(f"Injecting confirmed tool call: {tool} with args {args}")
    return [{
        "type": "tool_call",
        "name": tool,
        "id": f"call_{uuid4().hex[:8]}",
        "args": canon(args),  # normaliza tipos/formatos; NO añade campos
    }]


def _clean_flags_after_confirm(flags: List[str]) -> List[str]:
    """Limpia flags de confirmación/parametrización tras confirmar o cancelar."""
    return [f for f in flags if f not in ("confirmed", "needs_confirmation", "needs_params", "needs_proposal")]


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
    if isinstance(refs, dict) and refs.get("last_turn_indication") is not None:
        refs = dict(refs)
        refs["last_turn_indication"] = None
    return refs


def _handle_generic_tool_error(
    name: str,
    payload: Dict[str, Any],
    flags: List[str],
    refs: Dict[str, Any],
) -> tuple[List[str], Dict[str, Any]]:
    """
    Mapeo GENÉRICO de errores de tools a flags/refs, sin particularidades por herramienta.

    - Si hay 'missing_fields' (lista) -> needs_params + ask_spec
    - Si hay 'ask_spec' (dict)        -> needs_params + ask_spec
    - Si hay 'needs_update' True      -> needs_params + hint
    - Si no hay pistas, pedir reformulación -> needs_proposal + hint
    """
    if not isinstance(payload, dict):
        return flags, refs

    # Capturamos mensaje si vino
    try:
        _capture_indication_from_payload(payload, refs, name)
    except Exception:
        logger.exception("[post_tools_update][error] capture indication failed for %s", name)

    # 1) Campos faltantes explícitos
    if isinstance(payload.get("missing_fields"), list) and payload["missing_fields"]:
        refs["pending_info"] = {
            "ask_spec": {"missing_fields": list(payload["missing_fields"])},
        }
        if "needs_params" not in flags:
            flags.append("needs_params")
        return flags, refs

    # 2) Especificación de preguntas ya preparada por la tool
    if isinstance(payload.get("ask_spec"), dict) and payload["ask_spec"]:
        refs["pending_info"] = {
            "ask_spec": dict(payload["ask_spec"]),
        }
        if "needs_params" not in flags:
            flags.append("needs_params")
        return flags, refs

    # 3) Señal genérica de que falta actualizar algo
    if payload.get("needs_update") is True:
        refs.setdefault("pending_info", {})
        refs["pending_info"]["hint"] = "Faltan datos para completar la operación."
        if "needs_params" not in flags:
            flags.append("needs_params")
        return flags, refs

    # 4) Fallback genérico: pedir reformulación/propuesta
    refs.setdefault("pending_info", {})
    if not refs["pending_info"].get("hint"):
        refs["pending_info"]["hint"] = "No se pudo completar la operación. Propón cómo proceder."
    if "needs_proposal" not in flags:
        flags.append("needs_proposal")
    return flags, refs


def _pt_confirm_tool(
    state: LGState,
    name: str,
    flags: List[str],
    refs: Dict[str, Any],
    payload: Dict[str, Any],
    pending_tool_calls: List[Dict[str, Any]],
) -> tuple[List[str], Dict[str, Any], List[Dict[str, Any]]]:
    """
    Manejo genérico de confirm_tool SIN particularidades por tipo de herramienta.
    No reescribe ni añade argumentos: solo reenvía lo recibido.
      - confirmed  -> inyectar tool_call
      - revised    -> guardar en pending_info y pedir confirmación
      - cancelled  -> limpiar pending_info y flags de confirmación
    """
    p = get_pending(state) or {}
    st = (payload or {}).get("status")
    tool = (payload or {}).get("tool")
    args = (payload or {}).get("args")

    if st == "confirmed":
        if isinstance(tool, str) and isinstance(args, dict) and args:
            # Confirmación con propuesta explícita (tool+args) → ejecutar ya
            pending_tool_calls.extend(_inject_confirmed_tool(tool, args))
            logger.info("post_tools_update: confirmed with explicit proposal %s %s", tool, args)
            refs["pending_info"] = None
            flags = _clean_flags_after_confirm(flags)
        elif p.get("stage") == "confirm" and p.get("tool") and p.get("args"):
            # Confirmación referenciando propuesta guardada previamente
            pending_tool_calls.extend(_inject_confirmed_tool(p["tool"], p["args"]))
            refs["pending_info"] = None
            flags = _clean_flags_after_confirm(flags)
        else:
            # Confirmación sin propuesta → pedir al LLM que emita revise (propuesta)
            refs.setdefault("pending_info", {})
            refs["pending_info"]["hint"] = "Confirma qué tool del catálogo y con qué args quieres ejecutar."
            if "needs_proposal" not in flags:
                flags.append("needs_proposal")

    elif st == "revised":
        # El LLM propone tool+args pero NO ejecuta. Deja pending en stage=confirm
        if isinstance(tool, str) and isinstance(args, dict):
            refs["pending_info"] = {
                "stage": "confirm",
                "tool": tool,
                "args": canon(args),  # normaliza; NO añade campos
            }
            if "needs_confirmation" not in flags:
                flags.append("needs_confirmation")
            # Asegura que no quede needs_params si ahora ya hay propuesta completa
            flags = [f for f in flags if f != "needs_params"]

    elif st == "cancelled":
        refs["pending_info"] = None
        flags = _clean_flags_after_confirm(flags)

    # capturar 'message' si vino en el payload de confirm_tool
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

    # ============================== FAST PATH ==================================
    ltd = state.get("meta", {}).get("last_tool", {})
    if ltd.get("had_tool_messages"):
        name = (ltd.get("last_tool_name") or "")
        payload = _payload_dict(ltd.get("last_tool_payload", {}))

        logger.info(
            "[post_tools_update][fast] name=%s status=%s BEFORE flags=%s refs=%s",
            name, (payload or {}).get("status"), flags, list(refs.keys())
        )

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
            # Otras tools con handlers específicos (opcional por herramienta)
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

            # Capturar indicación genérica si la tool devolvió 'message'
            try:
                _capture_indication_from_payload(payload, refs, name)
            except Exception:
                logger.exception("[post_tools_update][fast] capture indication failed for %s", name)

            # Manejo genérico de errores (sin particularidad por tool)
            if isinstance(payload, dict) and payload.get("status") == "error":
                try:
                    flags, refs = _handle_generic_tool_error(name, payload, flags, refs)
                except Exception as e:
                    logger.exception("[post_tools_update][fast] generic error mapping failed for %s: %s", name, e)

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
            p = get_pending(state) or {}
            st = payload.get("status")
            tool = payload.get("tool")
            args = payload.get("args")

            if st == "confirmed":
                if isinstance(tool, str) and isinstance(args, dict) and args:
                    pending_tool_calls.extend(_inject_confirmed_tool(tool, args))
                    refs["pending_info"] = None
                    flags = _clean_flags_after_confirm(flags)
                    logger.info("post_tools_update: confirmed (fallback) with explicit proposal %s %s", tool, args)

                elif p.get("stage") == "confirm" and p.get("tool") and p.get("args"):
                    pending_tool_calls.extend(_inject_confirmed_tool(p["tool"], p["args"]))
                    refs["pending_info"] = None
                    flags = _clean_flags_after_confirm(flags)
                else:
                    refs.setdefault("pending_info", {})
                    refs["pending_info"]["hint"] = "Confirma qué tool del catálogo y con qué args quieres ejecutar."
                    if "needs_proposal" not in flags:
                        flags.append("needs_proposal")

            elif st == "revised":
                if isinstance(tool, str) and isinstance(args, dict):
                    refs["pending_info"] = {
                        "stage": "confirm",
                        "tool": tool,
                        "args": canon(args),
                    }
                    if "needs_confirmation" not in flags:
                        flags.append("needs_confirmation")
                    flags = [f for f in flags if f != "needs_params"]

            elif st == "cancelled":
                refs["pending_info"] = None
                flags = _clean_flags_after_confirm(flags)

        else:
            handler = POST_TOOL_HANDLERS.get(name)
            if not handler:
                try:
                    _capture_indication_from_payload(payload, refs, name)
                except Exception:
                    logger.exception("[post_tools_update][scan] capture indication failed for %s", name)
            else:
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

            # Capturar indicación genérica si la tool devolvió 'message'
            try:
                _capture_indication_from_payload(payload, refs, name)
            except Exception:
                logger.exception("[post_tools_update][scan] capture indication failed for %s", name)

            # Manejo genérico de errores (sin particularidad por tool)
            if isinstance(payload, dict) and payload.get("status") == "error":
                try:
                    flags, refs = _handle_generic_tool_error(name, payload, flags, refs)
                except Exception as e:
                    logger.exception("[post_tools_update][scan] generic error mapping failed for %s: %s", name, e)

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
