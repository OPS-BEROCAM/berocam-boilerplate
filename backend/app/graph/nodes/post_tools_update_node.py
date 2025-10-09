# app/graph/nodes/post_tools_update_node.py
from __future__ import annotations

"""
post_tools_update_node

Nodo responsable de:
- Plegar el resultado de herramientas (especialmente confirm_tool) en el estado (flags/refs).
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

from langchain_core.messages import AIMessage, ToolMessage, BaseMessage

from app.graph.state_types import LGState
from app.graph.post_tools_handlers import POST_TOOL_HANDLERS, _payload_dict
from app.graph.confirm_flow import get_pending, canon

logger = logging.getLogger(__name__)

def _normalize_create_orden_args(args: Dict[str, Any]) -> Dict[str, Any]:
    """Compat: si llega 'orden.servicio', lo convierte en 'orden.servicios' (array)."""
    try:
        orden = dict((args or {}).get("orden") or {})
    except Exception:
        return args

    if "servicios" not in orden and "servicio" in orden:
        svc = orden.get("servicio")
        servicios = []
        if isinstance(svc, list):
            for s in svc:
                if isinstance(s, dict):
                    servicios.append(s)
                else:
                    servicios.append({"nombre": str(s)})
        elif isinstance(svc, dict):
            servicios = [svc]
        elif svc is not None:
            servicios = [{"nombre": str(svc)}]

        orden.pop("servicio", None)
        orden["servicios"] = servicios

    args["orden"] = orden
    return args


def _inject_confirmed_tool(tool: str, args: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Construye el bloque de pending_tool_calls para ejecutar inmediatamente una WRITE confirmada."""
    # Normalización mínima para create_orden_tool
    if tool == "create_orden_tool" and isinstance(args, dict):
        args = _normalize_create_orden_args(dict(args))
    
    logger.debug(f"Injecting confirmed tool call: {tool} with args {args}")
    return [{
        "type": "tool_call",
        "name": tool,
        "id": f"call_{uuid4().hex[:8]}",
        "args": canon(args),
    }]


def _clean_flags_after_confirm(flags: List[str]) -> List[str]:
    """Limpia flags de confirmación/parametrización tras confirmar o cancelar."""
    return [f for f in flags if f not in ("confirmed", "needs_confirmation", "needs_params", "needs_proposal")]


def post_tools_update_node(state: LGState) -> Dict[str, Any]:
    # Copias mutables del estado
    flags: List[str] = list(state.get("flags") or [])
    refs: Dict[str, Any] = dict(state.get("refs") or {})
    pending_tool_calls: List[Dict[str, Any]] = []

    # ============================== FAST PATH ==================================
    # Cuando en este mismo turno se ejecutó al menos una tool, podemos usar las
    # señales directas que dejó el tools_node.  
    ltd = state.get("meta", {}).get("last_tool", {})

    if ltd.get("had_tool_messages"):
        name = (ltd.get("last_tool_name") or "")
        payload = _payload_dict(ltd.get("last_tool_payload",{}))

        logger.info(
            "[post_tools_update][fast] name=%s status=%s BEFORE flags=%s refs=%s",
            name, (payload or {}).get("status"), flags, list(refs.keys())
        )

        if name == "confirm_tool":
            p = get_pending(state) or {}
            st = (payload or {}).get("status")
            tool = (payload or {}).get("tool")
            args = (payload or {}).get("args")

            if st == "confirmed":
                if isinstance(tool, str) and isinstance(args, dict) and args:
                    # Confirmación con propuesta explícita (tool+args) → ejecutar ya
                    pending_tool_calls = _inject_confirmed_tool(tool, args)
                    logger.info("post_tools_update: confirmed with explicit proposal %s %s", tool, args)
                    refs["pending_info"] = None
                    flags = _clean_flags_after_confirm(flags)
                elif p.get("stage") == "confirm" and p.get("tool") and p.get("args"):
                    # Confirmación referenciando propuesta guardada previamente
                    pending_tool_calls = _inject_confirmed_tool(p["tool"], p["args"])
                    refs["pending_info"] = None
                    flags = _clean_flags_after_confirm(flags)
                else:
                    # Confirmación sin propuesta → pedir al LLM que emita revise (propuesta)
                    refs.setdefault("pending_info", {})
                    refs["pending_info"]["hint"] = (
                        "Confirma qué tool del catálogo y con qué args quieres ejecutar."
                    )
                    if "needs_proposal" not in flags:
                        flags.append("needs_proposal")

            elif st == "revised":
                # El LLM propone tool+args pero NO ejecuta. Deja pending en stage=confirm
                if isinstance(tool, str) and isinstance(args, dict):
                    if tool == "create_orden_tool":
                        args = _normalize_create_orden_args(dict(args))
                    refs["pending_info"] = {
                        "stage": "confirm",
                        "tool": tool,
                        "args": canon(args),
                    }
                    if "needs_confirmation" not in flags:
                        flags.append("needs_confirmation")
                    # Asegura que no quede needs_params si ahora ya hay propuesta completa
                    flags = [f for f in flags if f != "needs_params"]

            elif st == "cancelled":
                refs["pending_info"] = None
                flags = _clean_flags_after_confirm(flags)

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

        delta: Dict[str, Any] = {"flags": flags, "refs": refs, "meta": {"last_tool": {}}}

        if pending_tool_calls:
            delta["pending_tool_calls"] = pending_tool_calls
        logger.info(
            "[post_tools_update][fast] AFTER flags=%s refs=%s pending_tool_calls=%d",
            delta["flags"], list(delta["refs"].keys()), len(pending_tool_calls)
        )
             
        return delta

    # ============================== FALLBACK SCAN ===============================
    # Escanea ToolMessages posteriores al último AIMessage cuando no hubo fast path
    msgs: List[BaseMessage] = state.get("messages", [])
    if not msgs:
        return {}

    last_ai_idx: Optional[int] = None
    for i in range(len(msgs) - 1, -1, -1):
        if isinstance(msgs[i], AIMessage):
            last_ai_idx = i
            break
    if last_ai_idx is None:
        return {}

    tool_msgs: List[ToolMessage] = [m for m in msgs[last_ai_idx + 1:] if isinstance(m, ToolMessage)]
    if not tool_msgs:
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
                    # Confirmación con propuesta explícita
                    logger.info("post_tools_update: confirmed (fallback) with explicit proposal %s %s", tool, args)
                    pending_tool_calls = _inject_confirmed_tool(tool, args)
                    refs["pending_info"] = None
                    flags = _clean_flags_after_confirm(flags)
                elif p.get("stage") == "confirm" and p.get("tool") and p.get("args"):
                    # Confirmación referenciando una propuesta pendiente previa
                    pending_tool_calls = _inject_confirmed_tool(p["tool"], p["args"])
                    refs["pending_info"] = None
                    flags = _clean_flags_after_confirm(flags)
                else:
                    # Confirmación sin propuesta → pedir revise en el próximo paso
                    refs.setdefault("pending_info", {})
                    refs["pending_info"]["hint"] = (
                        "Confirma qué tool del catálogo y con qué args quieres ejecutar."
                    )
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

        # Resto de herramientas: handlers opcionales por tool
        handler = POST_TOOL_HANDLERS.get(name)
        if not handler:
            continue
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

    # Salida final del fallback
    delta: Dict[str, Any] = {"flags": flags, "refs": refs}
    if pending_tool_calls:
        delta["pending_tool_calls"] = pending_tool_calls
    
    logger.info(
        "[post_tools_update][fallback] AFTER flags=%s refs=%s pending_tool_calls=%d",
        delta["flags"], list(delta["refs"].keys()), len(pending_tool_calls)
    )
    return delta
