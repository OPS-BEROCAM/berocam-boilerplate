from __future__ import annotations
from typing import Any, Dict, List, Set
import logging
import re
import unicodedata
from uuid import uuid4

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage

from app.graph.flags import has_flag
from app.graph.utils.logger import log_messages_types
from app.graph.state_types import LGState

# ⬇️ helpers del flujo de confirmación
from app.graph.confirm_flow import (
    # estado/pending
    get_pending, set_pending_collecting, set_pending_confirm,
    # utilidades genéricas
    is_write_tool, validate_args_unified, build_ask_spec_from_schema, summarize_from_schema,
    canon,
    clear_pending
)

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

# ← preferir prerequisitos: 1) primero tool_select_address, 2) quitar create_orden si viene con draft
#ESTO DEBE RESOLVERSE CON METADATA EN LAS HERRAMIENTAS , METER GRUOPO Y
def _prefer_prereq_write(calls: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Reordena/filtra tool_calls mínimos cuando el LLM devuelve varias WRITE a la vez:
    - Si vienen upsert_orden_draft_tool y create_orden_tool, quita create_orden_tool.
    - Si vienen tool_select_address y upsert_orden_draft_tool, mueve tool_select_address al frente.
    """
    calls = list(calls or [])
    names = [c.get("name") for c in calls]

    """

    # 1) Nunca crear si aún estamos en draft: elimina create_orden_tool si vino con el draft
    if "upsert_orden_draft_tool" in names and "create_orden_tool" in names:
        calls = [c for c in calls if c.get("name") != "create_orden_tool"]
        names = [c.get("name") for c in calls]

    # 2) Si hay selección de dirección y draft juntos, ejecuta PRIMERO la dirección
    if "tool_select_address" in names and "upsert_orden_draft_tool" in names:
        sel = [c for c in calls if c.get("name") == "tool_select_address"]
        others = [c for c in calls if c.get("name") != "tool_select_address"]
        calls = sel + others
    """
    if not calls:
        return calls  # return the same reference

    def _num(v, default=float("inf")) -> float:
        try:
            return float(v)
        except Exception:
            return default

    min_level = min(_num(c.get("level")) for c in calls)
    lvl_filtered = [c for c in calls if _num(c.get("level")) == min_level]

    min_priority = min(_num(c.get("priority")) for c in lvl_filtered)
    pri_filtered = [c for c in lvl_filtered if _num(c.get("priority")) == min_priority]

    # In-place: sustituye el contenido de `calls` por los seleccionados
    calls[:] = pri_filtered
    return calls
     

# ===== helpers “sí / no” =====
YES_RE = re.compile(r"\b(s[ií]|ok|okay|vale|de acuerdo|confirmo|adelante|proced[eo]?)\b", re.I)
NO_RE  = re.compile(r"\b(no|cancel|cancela|mejor no|espera)\b", re.I)

def _last_human_text(msgs):
    for m in reversed(msgs or []):
        if isinstance(m, HumanMessage):
            return (m.content or "").strip()
    return ""

def _normalize_confirmation(user_text: str) -> str:
    """
    Mapea respuestas del usuario a: 'yes' | 'no' | 'revise'
    """
    t = unicodedata.normalize("NFKD", (user_text or "").strip().lower())
    t = "".join(ch for ch in t if not unicodedata.combining(ch))
    if YES_RE.search(t): return "yes"
    if NO_RE.search(t):  return "no"
    return "revise"

def strip_toolcalls_node_factory(get_tools_from_state):
    """
    Nodo 'strip':
      1) Filtra toolcalls por tools permitidas.
      2) Gating para WRITE:
         - READ → pasa.
         - WRITE → nunca pasa directo: se valida y se empuja confirm_tool (pending.confirm o collecting).
      3) Sustituye el último AIMessage por uno con solo toolcalls 'gated' (solo READ).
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

        # 1) Tools permitidas *en este punto* del grafo
        allowed_tools, _, _ = get_tools_from_state(state)
        allowed_names: Set[str] = {getattr(t, "name", "") for t in allowed_tools}
        by_name: Dict[str, Any] = {getattr(t, "name", ""): t for t in allowed_tools}

        # Copias de refs/flags para devolver delta (necesarias pronto por el PASO 1)
        new_refs = dict(state.get("refs", {}) or {})
        new_flags = list(state.get("flags", []) or [])

        # ===== MINIPATCH confirmación rápida “sí/no” =====
        pending = get_pending(state) or {}
        flags_now = list(state.get("flags") or [])
        if "decision_analisys" in flags_now and (pending.get("stage") in {"confirm", "confirm_asked"}):
            user_txt = _last_human_text(state.get("messages"))
            decision = _normalize_confirmation(user_txt)
            if decision in {"yes", "no"}:
                forced_call = [{
                    "type": "tool_call",
                    "name": "confirm_tool",
                    "id": f"call_{uuid4().hex[:8]}",
                    "args": {
                        "decision": decision,
                        "tool": pending.get("tool"),
                        "args": pending.get("args") or {}
                    }
                }]
                kw = dict(ai.additional_kwargs or {})
                kw.pop("tool_calls", None)
                new_ai = AIMessage(
                    content=ai.content,
                    additional_kwargs=kw,
                    response_metadata=getattr(ai, "response_metadata", None),
                    id=getattr(ai, "id", None),
                    tool_calls=forced_call,
                )
                new_flags = [f for f in flags_now if f != "decision_analisys"]
                log.info("[strip] Minipatch decision_analisys -> confirm_tool(decision=%s)", decision)
                return {"messages": [new_ai], "flags": new_flags}
        # ===== FIN MINIPATCH =====

        tcalls = ai.tool_calls or []
        print(f"TOOL CALLS ORGINALES:{tcalls}")
        if not tcalls:
            log.info("Sin tool_calls en el último AIMessage; nada que hacer.")
            return {"messages": []}

        # 2) Filtrado y preferencia de prerequisitos
        filtered_by_name = [tc for tc in tcalls if (tc.get("name") in allowed_names)]
        filtered_by_name = _prefer_prereq_write(filtered_by_name)
        log.info("TOOL CALLS TRAS prefer_prereq_write:%s", filtered_by_name)

        # # === PASO 1: si priorizamos `tool_select_address` y el `upsert_orden_draft_tool` quedó fuera,
        # #             guardamos el borrador descartado en refs["draft_orden_candidate"] para lanzarlo después.
        # try:
        #     has_select = any(c.get("name") == "tool_select_address" for c in filtered_by_name)
        #     original_upserts = [c for c in tcalls if c.get("name") == "upsert_orden_draft_tool"]
        #     filtered_upserts = [c for c in filtered_by_name if c.get("name") == "upsert_orden_draft_tool"]
        #     if has_select and original_upserts and not filtered_upserts:
        #         candidate_args = (original_upserts[0].get("args") or {})
        #         new_refs["draft_orden_candidate"] = canon(candidate_args)
        #         log.info("Gating: guardado draft_orden_candidate para post-select: %s", new_refs["draft_orden_candidate"])
        # except Exception:
        #     log.exception("Error guardando draft_orden_candidate en PASO 1")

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

        # 3) Gating WRITE/READ
        if pending.get("stage") in {"confirm","collecting"}:
            write_seen = True

        gated: List[Dict] = []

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

        def _check_confirm_readiness(tool, raw_args, state, name: str):
            outcome = validate_args_unified(tool, raw_args, state)
            _del_flag("confirmed")  # seguridad
            if outcome.ok:
                summary = summarize_from_schema(tool, outcome.args_norm)
                _set_pending_confirm(name, outcome.args_norm, summary=summary)
                _add_flag("needs_confirmation")
                _del_flag("needs_params")
                log.info(f"WRITE bloqueada y puesta en pending.confirm: {name} args={outcome.args_norm}")
            else:
                fields_to_ask = outcome.missing if outcome.reason == "missing" else outcome.suggest_fields
                ask_spec = build_ask_spec_from_schema(tool, fields_to_ask, state)
                _set_pending_collecting(name, outcome.args_norm, fields_to_ask, note=outcome.message)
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

            # READ → pasa
            if not is_write_tool(tool):
                log.info(f"TOOL READ detectada: {name} con args={raw_args}")
                if pending.get("stage") in {"confirm","collecting"}:
                    if name == "confirm_tool":
                        d = _decision(call)
                        if pending.get("stage") == "collecting" and d == "yes":
                            continue
                        if pending.get("tool") not in allowed_names:
                            clear_pending(state)
                            continue
                        _check_confirm_readiness(tool, raw_args, state, name)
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
                # MUY INCORRECTO: NO PUEDO REFERENCIAR TOOLS DE NEGOCIO
                # if name == "tool_select_address":
                #     new_refs["address_selected_candidate"] = canon(raw_args or {})
                #     log.info(f"[strip] Guardado address_selected_candidate={new_refs['address_selected_candidate']}")
                # if name == "upsert_orden_draft_tool":
                #     new_refs["draft_orden_candidate"] = canon(raw_args or {})
                #     log.info(f"[strip] Guardado draft_orden_candidate={new_refs['draft_orden_candidate']}")
                ignored_writes.append({"tool": name, "args": canon(raw_args)})
                log.info(f"WRITE ignorada por política 1-por-turno: {name}")
                continue

            write_seen = True

            # WRITE → nunca pasa directo; empujamos confirm_tool
            log.info(f"TOOL WRITE detectada: {name} con args={raw_args}")
            _check_confirm_readiness(tool, raw_args, state, name)
            gated.append({
                "id": call.get("id"),
                "name": "confirm_tool",
                "args": {
                    "decision": "revise",
                    "tool": name,
                    "args": canon(raw_args),
                },
            })

        # 4) ¿Cambió la lista de tool_calls?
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

        # 5) Reemplaza el último AIMessage con las tool_calls 'gated'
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
