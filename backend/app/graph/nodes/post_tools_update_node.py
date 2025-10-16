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
from datetime import datetime

from langchain_core.messages import AIMessage, ToolMessage, BaseMessage

from app.graph.state_types import LGState
from app.graph.post_tools_handlers import POST_TOOL_HANDLERS, _payload_dict
from app.graph.confirm_flow import get_pending, canon

from app.graph.tools_pkg.orden_upsert_tool import _absorb_drafts_and_flags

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
    # --- CAMBIO MÍNIMO: remap tool_create_order -> orden_upsert_tool y adaptar args ---
    tool = (tool or "").strip()
    args = dict(args or {})

    if tool == "tool_create_order":
        legacy = dict(args or {})
        service_id = legacy.get("service_id") or legacy.get("servicio_id") or legacy.get("service")
        address_id = legacy.get("address_id") or legacy.get("direccion_id") or legacy.get("address")
        client_id  = legacy.get("client_id")  or legacy.get("cliente_id")   or legacy.get("client")
        dt_raw     = legacy.get("date") or legacy.get("fecha") or legacy.get("datetime")
        price      = legacy.get("price") or legacy.get("precio") or legacy.get("importe")

        fecha = None
        hora_inicio = None
        if isinstance(dt_raw, str):
            try:
                dt = datetime.fromisoformat(dt_raw.replace("Z", ""))
                fecha = dt.date().isoformat()           # 'YYYY-MM-DD'
                hora_inicio = dt.time().strftime("%H:%M:%S")  # 'HH:MM:SS'
            except Exception:
                # Si no es ISO válido, lo dejamos pasar (orden_upsert_tool intentará coercer)
                pass

        new_args: Dict[str, Any] = {"confirmado": True}

        if client_id:
            new_args["cliente"] = {"id": client_id}
        if address_id:
            new_args["direccion"] = {"id": address_id}

        servicios = []
        if service_id:
            servicios.append({"servicio_id": service_id, "cantidad": 1})
        if servicios:
            new_args["servicios"] = servicios

        orden: Dict[str, Any] = {}
        if fecha:
            orden["fecha"] = fecha
        if hora_inicio:
            orden["hora_inicio"] = hora_inicio
        if price is not None:
            # El helper de upsert propagará 'orden.precio' a cada servicio si no tienen precio_unitario
            orden["precio"] = price
        if orden:
            new_args["orden"] = orden

        tool = "orden_upsert_tool"
        args = _normalize_create_orden_args(new_args)

    # Normalización mínima para orden_upsert_tool
    if tool == "orden_upsert_tool" and isinstance(args, dict):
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
                    if name == "confirm_tool":
                        p = get_pending(state) or {}
                        st = (payload or {}).get("status")
                        tool = (payload or {}).get("tool")
                        args = (payload or {}).get("args")

                        if st == "confirmed":
                            if isinstance(tool, str) and isinstance(args, dict) and args:
                                # c1: ENFORCE PRECONDICIÓN para create_orden_tool
                                # if tool == "create_orden_tool" and "order_available" not in flags and "draft_orden" not in refs:
                                #     refs.setdefault("pending_info", {})
                                #     refs["pending_info"]["hint"] = (
                                #         "Antes de crear la orden, propone upsert_orden_draft_tool para registrar servicios/fecha/hora."
                                #     )
                                #     if "needs_proposal" not in flags:
                                #         flags.append("needs_proposal")
                                #     # Limpia el ciclo de confirmación: no podemos ejecutar aún
                                #     flags = _clean_flags_after_confirm(flags)
                                #     pending_tool_calls = []     # <- MUY IMPORTANTE: NO inyectar nada
                                # else:
                                pending_tool_calls = _inject_confirmed_tool(tool, args)
                                refs["pending_info"] = None
                                flags = _clean_flags_after_confirm(flags)
                            elif p.get("stage") == "confirm" and p.get("tool") and p.get("args"):
                                pending_tool_calls = _inject_confirmed_tool(p["tool"], p["args"])
                                refs["pending_info"] = None
                                flags = _clean_flags_after_confirm(flags)
                            else:
                                refs.setdefault("pending_info", {})
                                refs["pending_info"]["hint"] = (
                                    "Confirma qué tool del catálogo y con qué args quieres ejecutar."
                                )
                                if "needs_proposal" not in flags:
                                    flags.append("needs_proposal")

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
                    if tool == "orden_upsert_tool":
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
                
            # capturar 'message' si vino en el payload de confirm_tool
            try:
                _capture_indication_from_payload(payload, refs, name)
            except Exception:
                logger.exception("[post_tools_update][fast] capture indication failed for %s", name)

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
            
            flags, refs = _absorb_drafts_and_flags(payload, flags, refs)

            # ==================== CAMBIO MÍNIMO (PASO 2) ====================
            # Si acaba de ejecutarse correctamente tool_select_address y había un
            # borrador ignorado por la política 1-write (refs['draft_orden_candidate']),
            # encolamos un confirm_tool(revise) para upsert_orden_draft_tool con esos args.
            # if name == "tool_select_address":
            #     st = (payload or {}).get("status")
            #     if st in {"ok", "updated", "selected"}:
            #         cand = refs.pop("draft_orden_candidate", None)
            #         if isinstance(cand, dict) and cand:
            #             pending_tool_calls.append({
            #                 "type": "tool_call",
            #                 "name": "confirm_tool",
            #                 "id": f"call_{uuid4().hex[:8]}",
            #                 "args": {
            #                     "decision": "revise",
            #                     "tool": "upsert_orden_draft_tool",
            #                     "args": canon(cand),
            #                 },
            #             })
            #             logger.info("[post_tools_update][fast] Encolado confirm_tool(revise) -> upsert_orden_draft_tool tras tool_select_address OK")
            # ================== FIN CAMBIO MÍNIMO (PASO 2) ====================

            # ==================== CAMBIO NUEVO (PASO 1) ====================
            # Si acaba de ejecutarse correctamente upsert_orden_draft_tool y ya hay
            # dirección/cliente seleccionados, encolamos confirm_tool(revise) para
            # create_orden_tool con los args necesarios. Esto NO ejecuta la write;
            # solo fuerza ask_confirmation en el siguiente paso del LLM.
            # if name == "upsert_orden_draft_tool":
            #     st = (payload or {}).get("status")
            #     if st in {"ok", "updated"}:
            #         addr_ctx = refs.get("address_ctx", {}) or {}
            #         sel_addr = addr_ctx.get("selected_address_id")
            #         sel_client = addr_ctx.get("selected_client_id")
            #         if sel_addr and sel_client:
            #             args_create = {
            #                 "confirmado": True,
            #                 "cliente": sel_client,
            #                 "direccion": sel_addr,
            #                 # Convención: que el create_orden_tool tome el último draft disponible
            #                 # (en tus logs el LLM ya proponía "orden": "upsert_orden_draft_tool").
            #                 "orden": "upsert_orden_draft_tool",
            #             }
            #             # Guardamos propuesta para que el LLM pida confirmación
            #             refs["pending_info"] = {
            #                 "stage": "confirm",
            #                 "tool": "create_orden_tool",
            #                 "args": canon(args_create),
            #             }
            #             if "needs_confirmation" not in flags:
            #                 flags.append("needs_confirmation")

            #             # Encolamos la propuesta como confirm_tool(revise) para que el
            #             # ciclo de tools la pliegue y active el modo ask_confirmation.
            #             pending_tool_calls.append({
            #                 "type": "tool_call",
            #                 "name": "confirm_tool",
            #                 "id": f"call_{uuid4().hex[:8]}",
            #                 "args": {
            #                     "decision": "revise",
            #                     "tool": "create_orden_tool",
            #                     "args": canon(args_create),
            #                 },
            #             })
            #             logger.info("[post_tools_update][fast] Encolado confirm_tool(revise) -> create_orden_tool tras upsert_orden_draft_tool OK")
            # # ================== FIN CAMBIO NUEVO (PASO 1) ====================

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
    # Escanea ToolMessages posteriores al último AIMessage cuando no hubo fast path
    msgs: List[BaseMessage] = state.get("messages", [])
    if not msgs:
        # limpiar si existía
        if refs.get("last_turn_indication") is not None:
            return {"refs": _clear_last_turn_indication(refs)}
        return {}

    last_ai_idx: Optional[int] = None
    for i in range(len(msgs) - 1, -1, -1):
        if isinstance(msgs[i], AIMessage):
            last_ai_idx = i
            break
    if last_ai_idx is None:
        # limpiar si existía
        if refs.get("last_turn_indication") is not None:
            return {"refs": _clear_last_turn_indication(refs)}
        return {}

    tool_msgs: List[ToolMessage] = [m for m in msgs[last_ai_idx + 1:] if isinstance(m, ToolMessage)]
    if not tool_msgs:
        # limpiar si existía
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
                    # # c1: ENFORCE PRECONDICIÓN para create_orden_tool
                    # if tool == "create_orden_tool" and "order_available" not in flags and "draft_orden" not in refs:
                    #     refs.setdefault("pending_info", {})
                    #     refs["pending_info"]["hint"] = (
                    #         "Antes de crear la orden, propone upsert_orden_draft_tool para registrar servicios/fecha/hora."
                    #     )
                    #     if "needs_proposal" not in flags:
                    #         flags.append("needs_proposal")
                    #     flags = _clean_flags_after_confirm(flags)
                    #     pending_tool_calls = []  # NO inyectar nada
                    # else:
                    pending_tool_calls = _inject_confirmed_tool(tool, args)
                    refs["pending_info"] = None
                    flags = _clean_flags_after_confirm(flags)
                    logger.info("post_tools_update: confirmed (fallback) with explicit proposal %s %s", tool, args)
                elif p.get("stage") == "confirm" and p.get("tool") and p.get("args"):
                    pending_tool_calls = _inject_confirmed_tool(p["tool"], p["args"])
                    refs["pending_info"] = None
                    flags = _clean_flags_after_confirm(flags)
                else:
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

        else:
            # Resto de herramientas: handlers opcionales por tool
            handler = POST_TOOL_HANDLERS.get(name)
            if not handler:
                flags, refs = _absorb_drafts_and_flags(payload, flags, refs)
                try:
                    _capture_indication_from_payload(payload, refs, name)
                except Exception:
                    logger.exception("[post_tools_update][scan] capture indication failed for %s", name)

                # =============== CAMBIO MÍNIMO (PASO 2) EN FALLBACK ===============
                # if name == "tool_select_address":
                #     st = (payload or {}).get("status")
                #     if st in {"ok", "updated", "selected"}:
                #         cand = refs.pop("draft_orden_candidate", None)
                #         if isinstance(cand, dict) and cand:
                #             pending_tool_calls.append({
                #                 "type": "tool_call",
                #                 "name": "confirm_tool",
                #                 "id": f"call_{uuid4().hex[:8]}",
                #                 "args": {
                #                     "decision": "revise",
                #                     "tool": "upsert_orden_draft_tool",
                #                     "args": canon(cand),
                #                 },
                #             })
                #             logger.info("[post_tools_update][scan] Encolado confirm_tool(revise) -> upsert_orden_draft_tool tras tool_select_address OK")
                # # ============= FIN CAMBIO MÍNIMO (PASO 2) EN FALLBACK =============
                # # =============== CAMBIO NUEVO (PASO 1) EN FALLBACK ===============
                # if name == "upsert_orden_draft_tool":
                #     st = (payload or {}).get("status")
                #     if st in {"ok", "updated"}:
                #         addr_ctx = refs.get("address_ctx", {}) or {}
                #         sel_addr = addr_ctx.get("selected_address_id")
                #         sel_client = addr_ctx.get("selected_client_id")
                #         if sel_addr and sel_client:
                #             args_create = {
                #                 "confirmado": True,
                #                 "cliente": sel_client,
                #                 "direccion": sel_addr,
                #                 "orden": "upsert_orden_draft_tool",
                #             }
                #             refs["pending_info"] = {
                #                 "stage": "confirm",
                #                 "tool": "create_orden_tool",
                #                 "args": canon(args_create),
                #             }
                #             if "needs_confirmation" not in flags:
                #                 flags.append("needs_confirmation")
                #             pending_tool_calls.append({
                #                 "type": "tool_call",
                #                 "name": "confirm_tool",
                #                 "id": f"call_{uuid4().hex[:8]}",
                #                 "args": {
                #                     "decision": "revise",
                #                     "tool": "create_orden_tool",
                #                     "args": canon(args_create),
                #                 },
                #             })
                #             logger.info("[post_tools_update][scan] Encolado confirm_tool(revise) -> create_orden_tool tras upsert_orden_draft_tool OK")
                # # ============= FIN CAMBIO NUEVO (PASO 1) EN FALLBACK =============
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
            
            flags, refs = _absorb_drafts_and_flags(payload, flags, refs)
            try:
                _capture_indication_from_payload(payload, refs, name)
            except Exception:
                logger.exception("[post_tools_update][scan] capture indication failed for %s", name)

            # =============== CAMBIO MÍNIMO (PASO 2) EN FALLBACK (con handler) ===============
            # if name == "tool_select_address":
            #     st = (payload or {}).get("status")
            #     if st in {"ok", "updated", "selected"}:
            #         cand = refs.pop("draft_orden_candidate", None)
            #         if isinstance(cand, dict) and cand:
            #             pending_tool_calls.append({
            #                 "type": "tool_call",
            #                 "name": "confirm_tool",
            #                 "id": f"call_{uuid4().hex[:8]}",
            #                 "args": {
            #                     "decision": "revise",
            #                     "tool": "upsert_orden_draft_tool",
            #                     "args": canon(cand),
            #                 },
            #             })
            #             logger.info("[post_tools_update][scan] Encolado confirm_tool(revise) -> upsert_orden_draft_tool tras tool_select_address OK (handler)")
            # # ============= FIN CAMBIO MÍNIMO (PASO 2) EN FALLBACK (con handler) =============

            # # =============== CAMBIO NUEVO (PASO 1) EN FALLBACK (con handler) ===============
            # if name == "upsert_orden_draft_tool":
            #     st = (payload or {}).get("status")
            #     if st in {"ok", "updated"}:
            #         addr_ctx = refs.get("address_ctx", {}) or {}
            #         sel_addr = addr_ctx.get("selected_address_id")
            #         sel_client = addr_ctx.get("selected_client_id")
            #         if sel_addr and sel_client:
            #             args_create = {
            #                 "confirmado": True,
            #                 "cliente": sel_client,
            #                 "direccion": sel_addr,
            #                 "orden": "upsert_orden_draft_tool",
            #             }
            #             refs["pending_info"] = {
            #                 "stage": "confirm",
            #                 "tool": "create_orden_tool",
            #                 "args": canon(args_create),
            #             }
            #             if "needs_confirmation" not in flags:
            #                 flags.append("needs_confirmation")
            #             pending_tool_calls.append({
            #                 "type": "tool_call",
            #                 "name": "confirm_tool",
            #                 "id": f"call_{uuid4().hex[:8]}",
            #                 "args": {
            #                     "decision": "revise",
            #                     "tool": "create_orden_tool",
            #                     "args": canon(args_create),
            #                 },
            #             })
            #             logger.info("[post_tools_update][scan] Encolado confirm_tool(revise) -> create_orden_tool tras upsert_orden_draft_tool OK (handler)")
            # # ============= FIN CAMBIO NUEVO (PASO 1) EN FALLBACK (con handler) =============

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
