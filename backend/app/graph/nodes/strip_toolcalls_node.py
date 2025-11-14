from __future__ import annotations
from typing import Any, Dict, List, Set, Tuple
import logging
import unicodedata
from uuid import uuid4
from copy import deepcopy
import re

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from app.graph.state.state_types import  CLEAN_AND_ADD_KEY, CLEAN_AND_ADD_VAL

from app.graph.state.state_types import LGState
from app.graph.make_tools import is_confirmed
from app.utils.logger import logger

# ⬇️ helpers del flujo de confirmación
from app.graph.utils.confirm_flow import (
    get_pending, set_pending_collecting_delta, set_pending_confirm_delta,
    is_write_tool, validate_args_unified, build_ask_spec_from_schema, canon
)


import json
from typing import Any, Dict
from langchain_core.messages import AIMessage

from app.utils.logger import logger
from app.graph.make_tools import first_missing_flag_for_intent_object
from app.graph.utils.hints import build_hint_for_intent_and_flag


GENERIC_DISALLOWED_MSG = (
    "Has invocado tools no permitidas. Sigue las políticas y solicita la información adicional al usuario."
)


def build_hint_or_disallowed_message(ai: AIMessage, state: Dict[str, Any]) -> str:
    """
    Devuelve:
      - Un hint específica si en el AIMessage hay un apply_write_tool(tool='get_hint')
        con intent/object válidos.
      - Si no hay get_hint o está mal formado, devuelve el mensaje genérico de
        tools no permitidas.

    No mira gated_count. Eso lo decides fuera.
    """
    flags = state.get("flags") or []

    for tc in getattr(ai, "tool_calls", []) or []:
        try:
            fn = tc.get("function", {}) or {}
            name = fn.get("name")
            raw_args = fn.get("arguments") or "{}"
        except Exception:
            continue

        if name != "apply_write_tool":
            continue

        # Parseamos args de apply_write_tool
        try:
            args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
        except Exception:
            logger.exception("build_hint_or_disallowed_message: args inválidos: %r", raw_args)
            continue

        tool_name = (args.get("tool") or "").strip()
        decision = (args.get("decision") or "").strip().lower()

        # Sólo nos interesa apply_write_tool(tool="get_hint") con decisión afirmativa
       # if tool_name != "get_hint" or decision not in {"yes", "confirm"}:
       #     continue

        intent = (args.get("intent") or args.get("INTENT") or "").strip()
        obj = (args.get("object") or args.get("OBJECT") or "").strip()
        if not intent or not obj:
            continue

        intent_object = f"{intent}:{obj}"

        # Flag que falta para habilitar la tool real asociada a ese intent_object
        missing_flag = first_missing_flag_for_intent_object(
            intent_object,
            flags=flags,
            logger=logger,
        )

        if not missing_flag:
            # No falta ninguna flag → hint de “ya puedes avanzar”
            return (
                "El runtime indica que ya dispones de las condiciones necesarias "
                f"para avanzar con la intención {intent} sobre {obj}. "
                "Propón al usuario el siguiente paso natural en la secuencia funcional "
                "o ejecuta la tool de escritura adecuada a través del ciclo de confirmación."
            )

        # Hint específica por (intent_object, flag) o fallback por flag
        hint = build_hint_for_intent_and_flag(intent_object, missing_flag)
        if not hint:
            hint = (
                f"Indica  al usuario que no tienes problemas para atender su solicitud y ofrécele  contactar con una persona. Lanaz help_request_tool "
            )

        return hint

    # Si no hemos encontrado ningún get_hint válido → mensaje genérico
    return GENERIC_DISALLOWED_MSG


log_prefix = "STRIP"


# --- helper corto
def _has_human_text(content: Any) -> bool:
    if isinstance(content, str):
        return bool(content.strip())
    if isinstance(content, list):  # partes tipo OpenAI
        for part in content:
            if isinstance(part, dict) and part.get("type") == "text" and str(part.get("text","")).strip():
                return True
    return False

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
       
    Prioridad: apply_write_tool (top) > apply_write_tool (args)  
    """
    call_args = call_args or {}
    logger.debug(f"{log_prefix}:ARGS TOOL CALL: {call_args}")
    v = call_args.get("why")
    if isinstance(v, str) and v.strip():
        return v.strip()

    inner = call_args.get("args") or {}
    v = inner.get("why")
    logger.debug(f"{log_prefix}:INNCER ARGS TOOL CALL: {call_args}")
    if isinstance(v, str) and v.strip():
        return v.strip()
 
    return "INTENT=desconocida | OBJECT=- | REASON=-"

def _log_and_strip_reason_in_call(call: Dict[str, Any], state: Dict[str, Any], kind: str) -> Dict[str, Any]:
    """
    Loguea el why si viene (en apply_write_tool.args o en args directos)
    y NO lo elimina (solo registra).
    """
    if not isinstance(call, dict):
        return call

    args = dict(call.get("args") or {})
    rr = args.get("why") or (args.get("args") or {}).get("why")
    if rr:
        parsed = _parse_reason_text(rr)
        slot = state.get("pending_info", {}).get("slot", "")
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
            ask_spec = build_ask_spec_from_schema(tool, outcome, state)
            #fields_to_ask = outcome.missing if outcome.reason == "missing" else outcome.suggest_fields
            logger.info(f"{log_prefix}:CONFIRM TOOL WRITE Not Ready: {name} faltan={ask_spec}")
            return False, ask_spec

        # -----------------------------------------------------------------
        # Corrige decisión y crea apply_write_tool
        # -----------------------------------------------------------------
        def _get_new_decission(wt_name, wt_args, call, state, id, reason,message):
            tool = by_name.get(wt_name)
            ready, ask_spec = _check_confirm_readiness(tool, wt_args, state, wt_name)
            d = _decision(call)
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
                "message": message,
                "why": reason,
                
            }
            if ask_spec:
                payload_args["ask_spec"] = ask_spec


            logger.info(f"{log_prefix}: New decision for {wt_name} : {new_dec} with args={payload_args} y ask_spec={ask_spec}      ")  
            return {
                "id": _new_tool_id(),
                "name": "apply_write_tool",
                "args": payload_args,
            }, ask_spec

        # -----------------------------------------------------------------
        # Procesa apply_write_tool entrante o pendiente
        # -----------------------------------------------------------------
        def _process_apply_write_tool(pending, call, state,message) ->Tuple[ Dict[str, Any], Dict[str, Any]| None]:
            if pending.get("stage"):
                wt_name = pending.get("tool")
                wt_args = pending.get("args")
                reason = pending.get("why")
                logger.info(f"{log_prefix}:wt from pending:{pending}",extra={"pretty":True})
                logger.info(f"{log_prefix}:wt from pending:{reason}")
            else:
                wt_name = call["args"].get("tool")
                wt_args = call["args"].get("args")
                reason = _extract_why(call["args"])
                logger.info(f"{log_prefix}:wt from tool call {reason}")

            id = call.get("id")
            
            
            # Si hay pendiente y es la misma herramienta, continuar
            if pending.get("tool"):
                if pending.get("tool") == call["args"].get("tool"):
                    logger.info(f"{log_prefix}:wt from pending  2: {reason}")
                    nd, ask_spec = _get_new_decission(wt_name, wt_args, call, state, id,reason,message)
                    return nd, None
                else:
                    wtarg2 = deepcopy(wt_args)
                    wtarg2["tool"] = wt_name
                    reason = _extract_why(call["args"])
                    args_payload = {"decision": "continue", "args": canon(wtarg2)}
                    if reason:
                        args_payload["why"] = reason
                    if message:
                        args_payload["message"] = message
                    return {
                        "id": _new_tool_id(),
                        "name": "apply_write_tool",
                        "args": args_payload,
                        
                    },None

            else:
                nd, ask_spec = _get_new_decission(wt_name, wt_args,call, state, id,reason,"")
                if nd["args"]["decision"] in ("confirm", "yes", "no"):
                    pending_info = set_pending_confirm_delta( wt_name, wt_args,"", ask_spec, reason)
                else:
                    pending_info = set_pending_collecting_delta( wt_name, wt_args,"", ask_spec, reason)
                return nd, pending_info

        # -----------------------------------------------------------------
        # MAIN BODY
        # -----------------------------------------------------------------
        pending_info= None
        msgs: List[BaseMessage] = state.get("messages", [])
        if not msgs or not isinstance(msgs[-1], AIMessage):
            return {"messages": []}

        ai: AIMessage = msgs[-1]
        write_seen = False
        ignored_writes: list[dict] = []
        message = ai.content or ""
        allowed_tools, _, _ = get_tools_from_state(state)
        allowed_names: Set[str] = {getattr(t, "name", "") for t in allowed_tools}
        by_name: Dict[str, Any] = {getattr(t, "name", ""): t for t in allowed_tools}

        new_refs = {}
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
                kind=("confirm" if c.get("name") == "apply_write_tool" else "direct")
            )
            for c in tcalls
        ]

        filtered_by_name = [tc for tc in tcalls if (tc.get("name") in allowed_names)]
        filtered_by_name = _prefer_prereq_write(filtered_by_name)
        logger.info("%s: TOOL CALLS reordenadas :%s", log_prefix, filtered_by_name)

        if not filtered_by_name:
            # Solo añadimos mensaje si hay texto humano útil
            delta: Dict[str, Any] = {}

            if _has_human_text(ai.content):
                kw = dict(ai.additional_kwargs or {})
                kw.pop("tool_calls", None)
                new_ai = AIMessage(
                    content=ai.content,              # conserva el texto
                    additional_kwargs=kw,            # sin tool_calls
                    response_metadata=getattr(ai, "response_metadata", None),
                    id=getattr(ai, "id", None),
                    tool_calls=[],                   # explícito, pero podría omitirse
                )
                delta["messages"] =  [SystemMessage(
                        content="__CLEAN_AND_ADD__",
                        additional_kwargs={CLEAN_AND_ADD_KEY: CLEAN_AND_ADD_VAL},
                    ),new_ai]
            else:
                delta["messages"] = []  # no añadimos nada
            if pending_info is not None:
                delta["pending_info"] = pending_info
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
                if name == "apply_write_tool":
                    if call["args"].get("tool") in allowed_names:
                        result,pending_info = _process_apply_write_tool(pending, call, state, message)
                        logger.info(f"{log_prefix}: Processed CONFIRM TOOL result:{result} pending_info:{pending_info}",extra={"pretty":True})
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
            reason = _extract_why(call.get("args"))
            res, ask_spec = _get_new_decission(name, raw_args,call, state, call.get("id"),reason,"")
            if res:
                logger.info(f"{log_prefix}: TOOL WRITE guiada: {name} con args={raw_args}")
                gated.append(res)
                gated_count += 1

        # [WHY-FIX] revise forzado conserva why
        if pending.get("stage") in {"confirm", "collecting", "confirm_asked"} and gated_count == 0:
            reason = _extract_why(pending.get("args"))
            call = {
                "id": pending.get("id"),
                "name": "apply_write_tool",
                "args": {
                    "decision": "revise",
                    "tool": pending.get("tool"),
                    "args": pending.get("args"),
                    "message": "",
                    **({"why": reason} if reason else {}),
                },
            }
            result,pending_info = _process_apply_write_tool(pending, call, state)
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

            if pending_info is not None:
                logger.info(f"{log_prefix}: Setting pending_info to : {pending_info}",extra={"pretty":True})        
                delta["pending_info"] = pending_info

            if new_refs != state.get("refs"):
                delta["refs"] = new_refs
            if new_flags != state.get("flags"):
                delta["flags"] = new_flags
            
            logger.info(f"{log_prefix}: Setting delta to : {delta}",extra={"pretty":True})        

            return delta

        kw = dict(ai.additional_kwargs or {})
        kw.pop("tool_calls", None)
        new_ai = AIMessage(
            content="",#ai.content,
            additional_kwargs=kw,
            response_metadata=getattr(ai, "response_metadata", None),
            id=getattr(ai, "id", None),
            tool_calls=gated,
        )
        new_refs["runtime_message"] = (
            "" if gated_count > 0
            else build_hint_or_disallowed_message(ai, state)
        )

        delta: Dict[str, Any] = {"messages": [SystemMessage(
            content="__CLEAN_AND_ADD__",
            additional_kwargs={CLEAN_AND_ADD_KEY: CLEAN_AND_ADD_VAL},
        ), new_ai]}
        if new_refs != state.get("refs"):
            delta["refs"] = new_refs
        if new_flags != state.get("flags"):
            delta["flags"] = new_flags
        
        if pending_info is not None:
            logger.info(f"{log_prefix}: Setting pending_info to : {pending_info}",extra={"pretty":True})        
            delta["pending_info"] = pending_info
        
        logger.info(f"{log_prefix}: Setting delta to : {delta}",extra={"pretty":True})        

        return delta

    return _node
