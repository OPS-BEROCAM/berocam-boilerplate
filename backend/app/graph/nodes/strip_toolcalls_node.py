from __future__ import annotations
from typing import Any, Dict, List, Set
import logging
import unicodedata
from uuid import uuid4
from copy import deepcopy
import re

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage

from app.graph.flags import has_flag
from app.graph.utils.logger import log_messages_types
from app.graph.state_types import LGState
from app.graph.make_tools import is_confirmed
from app.utils.logger import logger

# ⬇️ helpers del flujo de confirmación
from app.graph.confirm_flow import (
    get_pending, set_pending_collecting, set_pending_confirm,
    is_write_tool, validate_args_unified, build_ask_spec_from_schema, summarize_from_schema,
    canon,
    clear_pending
)

log_prefix = "STRIP"

# ---------------------------------------------------------------------
# [WHY-LOG] helpers de logging/stripping why
# ---------------------------------------------------------------------
def _parse_reason_text(r: str) -> dict:
    """Extrae INTENT, OBJECT, REASON del texto why (si existe)."""
    try:
        m = re.findall(r"(INTENT|OBJECT|REASON)=([^|]+)", r or "")
        return {k.lower(): v.strip() for k, v in m}
    except Exception:
        return {}

def _extract_why(call_args: Dict[str, Any] | None) -> str | None:
    """
    Devuelve el 'why' si aparece en:
      - call_args['why']
      - call_args['args']['why']
       
    Prioridad: confirm_tool (top) > confirm_tool (args)  
    """
    call_args = call_args or {}
    logger.info(f"{log_prefix}:ARGS TOOL CALL: {call_args}")
    v = call_args.get("why")
    if isinstance(v, str) and v.strip():
        return v.strip()

    inner = call_args.get("args") or {}
    v = inner.get("why")
    if isinstance(v, str) and v.strip():
        return v.strip()
 
    return "INTENT=desconocida | OBJECT=- | REASON=-"

def _log_and_strip_reason_in_call(call: Dict[str, Any], state: Dict[str, Any], kind: str) -> Dict[str, Any]:
    """
    Loguea el why si viene (en confirm_tool.args o en args directos)
    y NO lo elimina (solo registra).
    """
    if not isinstance(call, dict):
        return call

    args = dict(call.get("args") or {})
    rr = args.get("why") or (args.get("args") or {}).get("why")
    if rr:
        parsed = _parse_reason_text(rr)
        slot = (state.get("refs") or {}).get("pending_info", {}).get("slot", "")
        logger.info(
            "[REASON][%s] tool=%s slot=%s intent=%s object=%s reason=%s raw=%s",
            kind,
            call.get("name", ""),
            slot,
            parsed.get("intent", ""),
            parsed.get("object", ""),
            (parsed.get("reason", "")[:200]),
            rr[:200],
        )
        call["args"] = args
    return call


# ---------------------------------------------------------------------
# RESOLUCIÓN DE PRIORIDAD (level, priority)
# ---------------------------------------------------------------------
def _prefer_prereq_write(calls: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    calls = list(calls or [])
    if not calls:
        return calls
    def _num(v, default=float("inf")) -> float:
        try: return float(v)
        except Exception: return default
    min_level = min(_num(c.get("level")) for c in calls)
    lvl_filtered = [c for c in calls if _num(c.get("level")) == min_level]
    min_priority = min(_num(c.get("priority")) for c in lvl_filtered)
    pri_filtered = [c for c in lvl_filtered if _num(c.get("priority")) == min_priority]
    calls[:] = pri_filtered
    return calls


# ---------------------------------------------------------------------
# NODO STRIP
# ---------------------------------------------------------------------
def strip_toolcalls_node_factory(get_tools_from_state):

    def _node(state: LGState) -> Dict[str, Any]:

        # helpers internos
        def _add_flag(flag: str):
            if flag not in new_flags:
                new_flags.append(flag)
        def _del_flag(flag: str):
            if flag in new_flags:
                new_flags.remove(flag)
        def _set_pending_collecting(name: str, args: Dict[str, Any], missing: List[str], note: str | None = None):
            set_pending_collecting({"refs": new_refs, "flags": new_flags}, name, args, missing)
            if note and isinstance(new_refs.get("pending_info"), dict):
                new_refs["pending_info"]["note"] = note
        def _set_pending_confirm(name: str, args: Dict[str, Any], summary: str | None = None):
            set_pending_confirm({"refs": new_refs, "flags": new_flags}, name, args, summary=summary)

        def _decision(tc):
            dec = ((tc.get("args") or {}).get("decision") or "").lower()
            return "revise" if dec == "" else dec

        def _new_tool_id(prefix="tc"):
            return f"{prefix}_{uuid4().hex}"

        def _check_confirm_readiness(tool, raw_args, state, name: str) -> tuple[bool, list]:
            outcome = validate_args_unified(tool, raw_args, state)
            if outcome.ok:
                logger.info(f"{log_prefix} :CONFIRM TOOL Ready: {name} args={outcome.args_norm}")
                return True, []
            fields_to_ask = outcome.missing if outcome.reason == "missing" else outcome.suggest_fields
            logger.info(f"{log_prefix}:CONFIRM TOOL WRITE Not Ready: {name} faltan={fields_to_ask}")
            return False, build_ask_spec_from_schema(tool, fields_to_ask, state)

        # -----------------------------------------------------------------
        # Corrige decisión y crea confirm_tool
        # -----------------------------------------------------------------
        def _get_new_decission(wt_name, wt_args, state, id,reason):
            tool = by_name.get(wt_name)
            ready, missing = _check_confirm_readiness(tool, wt_args, state, wt_name)
            d = _decision(call)
            logger.info("%s: Tool %s - Preparada: %s", log_prefix, wt_name, ready)
            req_conf = is_confirmed(wt_name)
            if req_conf not in {"Runtime", "None", "Tool"}:
                logger.info(f"{log_prefix}: Inconsistencia en {wt_name} en tipo de confirmación:{req_conf}")

            st = list(state.get("flags", []) or [])
            flag_conf_required = bool("confirmation_required" in st)
            logger.info(f"{log_prefix}: {wt_name} Ready:{ready}- Requires Confirm :{req_conf}, LLM decision={d}")

            if ready:
                if req_conf == "Runtime":
                    new_dec = "confirm" if d == "revise" else d
                elif req_conf == "Tool":
                    new_dec = "confirm" if flag_conf_required else d
                else:
                    new_dec = "yes" if d in ("revise", "confirm") else d
            else:
                new_dec = "revise"

            # [WHY-FIX] extrae why
            #reason = _extract_why( wt_args)
            payload_args = {
                "decision": new_dec,
                "tool": wt_name,
                "args": canon(wt_args),
                "why": reason
            }
            if reason:
                payload_args["why"] = reason

            return {
                "id": _new_tool_id(),
                "name": "confirm_tool",
                "args": payload_args,
            }, missing

        # -----------------------------------------------------------------
        # Procesa confirm_tool entrante o pendiente
        # -----------------------------------------------------------------
        def _process_confirm_tool(pending, call, state) -> dict:
            if pending.get("stage") in {"confirm", "collecting", "confirm_asked"}:
                wt_name = pending.get("tool")
                wt_args = pending.get("args")
                reason = pending.get("reason")
                logger.info(f"{log_prefix}:wt from pending")
            else:
                wt_name = call["args"].get("tool")
                wt_args = call["args"].get("args")
                reason = _extract_why(call["args"])
                logger.info(f"{log_prefix}:wt from tool call")

            id = call.get("id")
            

            if pending.get("tool"):
                if pending.get("tool") == call["args"].get("tool"):
                    nd, missing = _get_new_decission(wt_name, wt_args, state, id,reason)
                    return nd
                else:
                    wtarg2 = deepcopy(wt_args)
                    wtarg2["tool"] = wt_name
                    reason = _extract_why(call["args"])
                    args_payload = {"decision": "continue", "args": canon(wtarg2)}
                    if reason:
                        args_payload["why"] = reason
                     
                    return {
                        "id": _new_tool_id(),
                        "name": "confirm_tool",
                        "args": args_payload,
                    }

            nd, missing = _get_new_decission(wt_name, wt_args, state, id,reason)
            if wt_name == pending.get("tool"):
                if nd["decision"] in ("confirm", "yes", "no"):
                    set_pending_confirm(state, wt_name, wt_args, missing, "")
                else:
                    set_pending_collecting(state, wt_name, wt_args, missing, "")
            return nd

        # -----------------------------------------------------------------
        # MAIN BODY
        # -----------------------------------------------------------------
        msgs: List[BaseMessage] = state.get("messages", [])
        if not msgs or not isinstance(msgs[-1], AIMessage):
            return {"messages": []}

        ai: AIMessage = msgs[-1]
        write_seen = False
        ignored_writes: list[dict] = []

        allowed_tools, _, _ = get_tools_from_state(state)
        allowed_names: Set[str] = {getattr(t, "name", "") for t in allowed_tools}
        by_name: Dict[str, Any] = {getattr(t, "name", ""): t for t in allowed_tools}

        new_refs = dict(state.get("refs", {}) or {})
        new_flags = list(state.get("flags", []) or [])
        pending = get_pending(state) or {}

        tcalls = ai.tool_calls or []
        logger.info(f"{log_prefix}: TOOL CALLS ORIGINALES:{tcalls}")
        if not tcalls:
            logger.info(f"{log_prefix}: Sin tool_calls; nada que hacer.")
            return {"messages": []}

        # [WHY-LOG] primero: loguear why
        tcalls = [
            _log_and_strip_reason_in_call(
                call=c, state=state,
                kind=("confirm" if c.get("name") == "confirm_tool" else "direct")
            )
            for c in tcalls
        ]

        filtered_by_name = [tc for tc in tcalls if (tc.get("name") in allowed_names)]
        filtered_by_name = _prefer_prereq_write(filtered_by_name)
        logger.info("%s: TOOL CALLS reordenadas :%s", log_prefix, filtered_by_name)

        if not filtered_by_name:
            kw = dict(ai.additional_kwargs or {})
            kw.pop("tool_calls", None)
            new_ai = AIMessage(
                content=ai.content,
                additional_kwargs=kw,
                response_metadata=getattr(ai, "response_metadata", None),
                id=getattr(ai, "id", None),
                tool_calls=[],
            )
            delta: Dict[str, Any] = {"messages": [new_ai]}
            if new_refs != state.get("refs"):
                delta["refs"] = new_refs
            if new_flags != state.get("flags"):
                delta["flags"] = new_flags
            return delta

        if pending.get("stage") in {"confirm", "continue", "collecting", "confirm_asked"}:
            write_seen = True

        gated: List[Dict] = []
        gated_count = 0

        for call in filtered_by_name:
            name = call.get("name")
            raw_args = call.get("args", {}) or {}
            tool = by_name.get(name)
            if tool is None:
                continue

            if not is_write_tool(tool):
                if name == "confirm_tool":
                    if call["args"].get("tool") in allowed_names:
                        result = _process_confirm_tool(pending, call, state)
                        if result:
                            write_seen = True
                            gated.append(result)
                            gated_count += 1
                    else:
                        logger.info(f"{log_prefix}: CONFIRM TOOL con tool no permitida: {call['args'].get('tool')}")
                else:
                    if pending.get("stage"):
                        logger.info(f"{log_prefix}: READ ignorada por política 1-por-turno: {name}")
                    else:
                        if call.get("name") in allowed_names and gated_count == 0:
                            gated.append(call)
                            gated_count += 1
                continue

            if write_seen or gated_count > 0:
                ignored_writes.append({"tool": name, "args": canon(raw_args)})
                logger.info(f"{log_prefix}: WRITE ignorada por política 1-por-turno: {name}")
                continue

            write_seen = True
            reason = _extract_why(call.get("why"))
            res, missing = _get_new_decission(name, raw_args, state, call.get("id"),reason)
            if res:
                logger.info(f"{log_prefix}: TOOL WRITE guiada: {name} con args={raw_args}")
                gated.append(res)
                gated_count += 1

        # [WHY-FIX] revise forzado conserva why
        if pending.get("stage") in {"confirm", "collecting", "confirm_asked"} and gated_count == 0:
            reason = _extract_why(pending.get("args"))
            call = {
                "id": pending.get("id"),
                "name": "confirm_tool",
                "args": {
                    "decision": "revise",
                    "tool": pending.get("tool"),
                    "args": pending.get("args"),
                    "message": "",
                    **({"why": reason} if reason else {}),
                },
            }
            result = _process_confirm_tool(pending, call, state)
            if result:
                write_seen = True
                gated.append(result)
                gated_count += 1

        changed_calls = (len(gated) != len(filtered_by_name)) or any(
            a.get("name") != b.get("name") or canon(a.get("args")) != canon(b.get("args"))
            for a, b in zip(gated, filtered_by_name)
        )
        if not changed_calls:
            delta: Dict[str, Any] = {"messages": []}
            if new_refs != state.get("refs"):
                delta["refs"] = new_refs
            if new_flags != state.get("flags"):
                delta["flags"] = new_flags
            return delta

        kw = dict(ai.additional_kwargs or {})
        kw.pop("tool_calls", None)
        new_ai = AIMessage(
            content=ai.content,
            additional_kwargs=kw,
            response_metadata=getattr(ai, "response_metadata", None),
            id=getattr(ai, "id", None),
            tool_calls=gated,
        )
        new_refs["runtime_message"] = (
            "" if gated_count > 0
            else "Has invocado tools no permitidas. Sigue las políticas y solicita la información adicional al usuario."
        )

        delta: Dict[str, Any] = {"messages": [new_ai]}
        if new_refs != state.get("refs"):
            delta["refs"] = new_refs
        if new_flags != state.get("flags"):
            delta["flags"] = new_flags

        return delta

    return _node
