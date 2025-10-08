from __future__ import annotations
from typing import Any, Dict, List, Set
import logging
from langchain_core.messages import AIMessage, BaseMessage
from app.graph.flags import has_flag
from app.graph.utils.logger import log_messages_types
from app.graph.state_types import LGState
from  uuid import uuid4
# ⬇️ importa los helpers del flujo de confirmación
from app.graph.confirm_flow import (
    # estado/pending
    get_pending, set_pending_collecting, set_pending_confirm,
    # utilidades genéricas
    is_write_tool, validate_args_unified, build_ask_spec_from_schema, summarize_from_schema,
    canon,
    clear_pending
)
 
 
# ... imports ya existentes ...
from uuid import uuid4
 
# Añade, si quieres, un helper local:
def _forced_no_tools_signal(original_calls: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [{
        "type": "tool_call",
        "name": "no_tools_signal",
        "id": f"forced_{uuid4().hex[:8]}",
        "args": {
            "reason": "blocked",
            "blocked": [tc.get("name") for tc in original_calls],
            "hint": (
                "No utilices herramientas. Responde al usuario con la información disponible "
                "o solicita únicamente los datos imprescindibles."
            ),
        },
    }]
 
def strip_toolcalls_node_factory(get_tools_from_state):
    """
    Nodo 'strip':
      1) Filtra toolcalls por tools permitidas (como ya hacías).
      2) Gating para tools WRITE:
         - READ → pasa.
         - WRITE con datos completos y confirmada → (YA NO pasa aquí). Se gestiona vía confirm y post_tools_update.
         - WRITE con datos completos y NO confirmada → pending(stage='confirm') + needs_confirmation.
         - WRITE incompleta/invalid → pending(stage='collecting') + ask_spec + needs_params.
      3) Sustituye el último AIMessage por uno con solo toolcalls 'allowed' (solo READ).
      4) Devuelve delta con messages y, además, con refs/flags actualizados.
    """
 
    def _node(state: LGState) -> Dict[str, Any]:
        db = state["runnable"]["db"]
        log = state["runnable"]["logger"] or logging.getLogger(__name__)
 
        msgs: List[BaseMessage] = state.get("messages", [])
        if not msgs or not isinstance(msgs[-1], AIMessage):
            return {"messages": []}
 
        ai: AIMessage = msgs[-1]
        write_seen = False
        ignored_writes: list[dict] = []
 
        # 1) Tools permitidas *en este punto* del grafo ( get_tools_from_state llama a make_tools)
        allowed_tools, _, _ = get_tools_from_state(state)
        allowed_names: Set[str] = {getattr(t, "name", "") for t in allowed_tools}
        by_name: Dict[str, Any] = {getattr(t, "name", ""): t for t in allowed_tools}
 
        tcalls = ai.tool_calls or []
        print(f"TOOL CALLS ORGINALES:{tcalls}")
        if not tcalls:
            log.info("Sin tool_calls en el último AIMessage; nada que hacer.")
            return {"messages": []}
 
        # 2) Filtrado inicial por nombre (igual que antes)
        filtered_by_name = [tc for tc in tcalls if (tc.get("name") in allowed_names)]
 
        if not filtered_by_name:
            # Ninguna permitida por nombre → limpiamos toolcalls (no inyectamos señales)
            kw = dict(ai.additional_kwargs or {})
            kw.pop("tool_calls", None)  # limpia cualquier rastro
            new_ai = AIMessage(
                content=ai.content,
                additional_kwargs=kw,
                response_metadata=getattr(ai, "response_metadata", None),
                id=getattr(ai, "id", None),
                tool_calls=[],  # sin tool_calls
            )
            return {"messages": [new_ai] }
 
        # 3) Aplicar gating WRITE/READ con validación unificada
       
        pending = get_pending(state) or {}
        if pending.get("stage") in {"confirm","collecting"}:
            write_seen = True
 
        gated: List[Dict] = []  # solo READ pasarán
 
        # Trabajaremos sobre copias de refs/flags y devolveremos delta
        new_refs = dict(state.get("refs", {}) or {})
        new_flags = list(state.get("flags", []) or [])
 
        # Helpers locales para operar sobre copias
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
            return ((tc.get("args") or {}).get("decision") or "").lower()
       
 
        def _check_confirm_readiness(tool, raw_args, state):
           
            outcome = validate_args_unified(tool, raw_args, state)
 
            # Cualquier confirmación se gestiona en post_tools_update tras confirm_tool.
            _del_flag("confirmed")  # seguridad

            if outcome.ok:
                # Datos completos → preparar CONFIRM (pending.stage='confirm')
                summary = summarize_from_schema(tool, outcome.args_norm)
                _set_pending_confirm(name, outcome.args_norm, summary=summary)
                _add_flag("needs_confirmation")
                _del_flag("needs_params")
                log.info(f"WRITE bloqueada y puesta en pending.confirm: {name} args={outcome.args_norm}")
            else:
                # Falta info o error de validación → COLLECTING
                fields_to_ask = outcome.missing if outcome.reason == "missing" else outcome.suggest_fields
                ask_spec = build_ask_spec_from_schema(tool, fields_to_ask, state)
                _set_pending_collecting(name, outcome.args_norm, fields_to_ask, note=outcome.message)
                # Adjunta ask_spec para que el LLM sepa qué pedir (defensa si pending_info existe)
                if isinstance(new_refs.get("pending_info"), dict):
                    new_refs["pending_info"]["ask_spec"] = ask_spec
                _add_flag("needs_params")
                _del_flag("needs_confirmation")
                log.info(f"WRITE bloqueada y puesta en pending.collecting: {name} faltan={fields_to_ask}")
 
 
        for call in filtered_by_name:
            name = call.get("name")
            raw_args = call.get("args", {}) or {}
            tool = by_name.get(name)
            if tool is None:
                continue
 
            # READ → pasa tal cual (normaliza args por consistencia)
 
 
            if not is_write_tool(tool):
                log.info(f"TOOL READ detectada: {name} con args={raw_args}")
                if pending.get("stage") in {"confirm","collecting"}:
                    if name == "confirm_tool":
                        d = _decision(call)
                        if pending.get("stage")=="collecting" and d == "yes":
                            continue
                        if pending.get("tool") not in allowed_names:
                            clear_pending(state)
                            continue
                        _check_confirm_readiness(tool, raw_args, state)
                        gated.append({
                            "id": call.get("id") or f"call_{uuid4().hex}",
                            "name": name,
                            "args": canon(raw_args),
                        })
                else:
                    gated.append({
                        "id": call.get("id") or f"call_{uuid4().hex}",
                        "name": name,
                        "args": canon(raw_args),
                    })                    
               
                continue
 
            # WRITE → solo la primera del turno
 
            if write_seen:
                ignored_writes.append({"tool": name, "args": canon(raw_args)})
                log.info(f"WRITE ignorada por política 1-por-turno: {name}")
                continue
            write_seen = True
 
            # WRITE → NUNCA pasa directamente desde el LLM.
            log.info(f"TOOL WRITE detectada: {name} con args={raw_args}")
            _check_confirm_readiness(tool, raw_args, state)
            # Importante: llamamos a confirm.
            gated.append({  
                "id": call.get("id"),
                "name": "confirm_tool",
                "args": {
                    "decision": "revise",
                    "tool": name,
                    "args": canon(raw_args),
                },        })
 
        # 4) ¿Cambió la lista de tool_calls?
        changed_calls = (len(gated) != len(filtered_by_name)) or any(
            a.get("name") != b.get("name") or canon(a.get("args")) != canon(b.get("args"))
            for a, b in zip(gated, filtered_by_name)
        )
 
        if not changed_calls:
            # No cambiamos las tool_calls; aun así devolvemos refs/flags si cambiaron
            delta: Dict[str, Any] = {"messages": []}
            if new_refs != state.get("refs"):
                delta["refs"] = new_refs
            if new_flags != state.get("flags"):
                delta["flags"] = new_flags
            return delta
 
        # 5) Reemplaza el último AIMessage con las tool_calls 'gated' (solo READ)
        log.info("MENSAJES ANTES DEL STRIP/GATING")
        log.info(f"Tool calls originales: {tcalls}")
        log.info(f"Tool calls filtradas por nombre: {filtered_by_name}")
        log.info(f"Tool calls finales tras gating (solo READ): {gated}")
 
        kw = dict(ai.additional_kwargs or {})
        kw.pop("tool_calls", None)
        new_ai = AIMessage(
            content=ai.content,
            additional_kwargs=kw,
            response_metadata=getattr(ai, "response_metadata", None),
            id=getattr(ai, "id", None),
            tool_calls=gated,
        )
 
       
        log.debug("[strip] tool_calls tras gating: %d", len(gated))
 
        delta: Dict[str, Any] = {"messages": [new_ai]}
        if new_refs != state.get("refs"):
            delta["refs"] = new_refs
        if new_flags != state.get("flags"):
            delta["flags"] = new_flags
         
        return delta
 
    return _node