# app/graph/nodes/safe_tools_node.py
from __future__ import annotations
from app.graph.utils.logger import log_messages_types
from uuid import uuid4

"""
Nodo de ejecución de tools con idempotencia y dedupe semántico.
- Evita duplicar ToolMessage en memoria (misma tanda del último AI).
- Idempotencia "física": (session_id, tool_call_id) vía CRUD.reserve_or_get().
- Dedupe semántico (opcional): si la tool declara metadata.dedupe, calcula
  fingerprint con utils/dedup.compute_fingerprint(strategy) y, si ya está hecho
  (CRUD.already_done), NO ejecuta la tool: inyecta ToolMessage sintético
  ("already_current") y registra record_success().
- Si no hay dedupe o no está hecho, ejecuta la tool, guarda con finish() y
  devuelve ToolMessage con el resultado.
"""
import json
import logging
import uuid
import re
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional, Tuple

from langchain_core.messages import BaseMessage, AIMessage, ToolMessage, HumanMessage

from app.crud.tool_execution import crud_tool_execution as crud
from app.graph.utils.dedup import compute_fingerprint  # registry de estrategias

log = logging.getLogger(__name__)

# --- utilidades locales -----------------------------------------------

def _to_tool_content(obj: Any) -> str:
    if isinstance(obj, str):
        return obj
    try:
        return json.dumps(obj, ensure_ascii=False, default=str)
    except Exception:
        return str(obj)

def _tools_by_name(tools: List[Any]) -> Dict[str, Any]:
    return {t.name: t for t in tools}

def _parse_tool_call(tc: dict) -> Tuple[str, dict, str]:
    tid = tc.get("id") or tc.get("tool_call_id") or f"gen_{uuid.uuid4().hex}"
    if "function" in tc:
        fn = tc["function"] or {}
        name = fn.get("name")
        raw = fn.get("arguments") or "{}"
    else:
        name = tc.get("name")
        raw = tc.get("args") or "{}"

    if isinstance(raw, str):
        try:
            args = json.loads(raw)
        except Exception:
            log.warning("arguments no es JSON válido (tid=%s): %r", tid, raw)
            args = {}
    else:
        args = raw if isinstance(raw, dict) else {}

    return name, args, tid

def _call_tool(tool: Any, args: Dict[str, Any]) -> Any:
    if hasattr(tool, "invoke"):
        return tool.invoke(args)
    if hasattr(tool, "run"):
        return tool.run(**args)
    return tool(**args)

def _dedupe_meta(tool_obj: Any) -> Dict[str, Any]:
    md = getattr(tool_obj, "metadata", {}) or {}
    dd = md.get("dedupe")
    # Si el único metadata es un booleano
    if dd is True:
        return {
            "enabled": True,
            "strategy": "default",
            "scope": "user",
            "cooldown_seconds": 0,
            "success_statuses": ["ok", "already_current"],
        }
    # Si es un dict
    if isinstance(dd, dict):
        return {
            "enabled": bool(dd.get("enabled", True)),
            "strategy": dd.get("strategy", "default"),
            "scope": dd.get("scope", "user"),
            "cooldown_seconds": int(dd.get("cooldown_seconds", 0)),
            "success_statuses": dd.get("success_statuses", ["ok", "already_current"]),
        }
    return {"enabled": False}

# --- gating de políticas (DNF: lista de listas) -----------------------

def _policies_met(tool_obj: Any, flags: List[str]) -> tuple[bool, List[str]]:
    """
    Evalúa si se cumplen las políticas definidas en tool.metadata.policies.
    policies es DNF: [[a,b], [c]] => basta cumplir TODA una sublista.
    Si no hay policies, se permite ejecutar.
    Devuelve (ok, missing_flags_de_la_conjunción_más_cercana).
    """
    md = getattr(tool_obj, "metadata", {}) or {}
    P = md.get("policies") or []
    if not isinstance(P, list) or not P:
        return True, []
    F = set(flags or [])

    # ¿alguna conjunción totalmente satisfecha?
    for conj in P:
        conj = list(conj or [])
        if all(f in F for f in conj):
            return True, []

    # calcular "faltantes" de la conjunción más cercana (heurística)
    best_missing: List[str] = []
    for conj in P:
        conj_list = list(conj or [])
        missing = [f for f in conj_list if f not in F]
        if not best_missing or len(missing) < len(best_missing):
            best_missing = missing
    return False, best_missing

# --- detección simple de afirmaciones del usuario ---------------------
AFFIRM_RE = re.compile(
    r"(?:^|\b)(sí|si|confirmo|confirmar|confirmada|ok|okay|vale|de acuerdo|"
    r"correcto|adelante|procedo|procede|hazlo|hecho|dale|tramítalo|tramitelo|"
    r"crear|crea|reserva|reservar|crea de nuevo|crear de nuevo)(?:\b|!|\.|,)",
    re.IGNORECASE,
)
NEGATIVE_RE = re.compile(
    r"(?:^|\b)(no|cancelar|cancela|no\s+(confirmo|crear|crees|procedas|reserva))",
    re.IGNORECASE,
)

def _looks_like_affirmation(text: Optional[str]) -> bool:
    if not text:
        return False
    t = text.strip()
    if NEGATIVE_RE.search(t):
        return False
    return bool(AFFIRM_RE.search(t))

# ----------------------------------------------------------------------

def safe_tools_node_factory(get_tools_from_state):
    def _node(state) -> Dict[str, Any]:
        msgs: List[BaseMessage] = state.get("messages", [])
        session_id: str = str(state.get("session_id", ""))
        user_id: Optional[str] = str(state.get("user_id")) if state.get("user_id") else None

        out: List[BaseMessage] = []

        # ----------------------------------------------
        # 1) FUENTE DE TOOL_CALLS: pending_tool_calls > último AIMessage
        # ----------------------------------------------
        pending_tool_calls = state.get("pending_tool_calls") or []

        ai: Optional[AIMessage] = None
        tool_calls_source: List[Dict[str, Any]] = []

        if pending_tool_calls:
            # Caso A: post_tools_update inyectó una WRITE confirmada (o varias)
            # Creamos un AIMessage sintético SOLO para alimentar este nodo.
            ai = AIMessage(content="", tool_calls=pending_tool_calls, id=f"synthetic_ai_{uuid4().hex[:8]}",)
            out.append(ai)
            tool_calls_source = pending_tool_calls
        else:
            # Caso B: flujo normal: tomar tool_calls del último AIMessage
            if not msgs or not isinstance(msgs[-1], AIMessage) or not (msgs[-1].tool_calls or []):
                log.debug("[tools] No hay tool_calls (ni pending_tool_calls); no se ejecutan tools.")
                return {"messages": []}
            ai = msgs[-1]
            tool_calls_source = ai.tool_calls or []

        db = state["runnable"]["db"]
        tools, _, _ = get_tools_from_state(state)
        tools_by_name = _tools_by_name(tools)

        # tool_calls ya ejecutadas (por id)
        already: set[str] = set()
        for m in reversed(msgs[:-1]):
            if isinstance(m, ToolMessage):
                if m.tool_call_id:
                    already.add(m.tool_call_id)
            elif isinstance(m, AIMessage):
                break

        any_emitted = False
        last_tool_name = ""
        last_tool_payload: Any = None
        last_tool_status = ""

        for tc in tool_calls_source:
            name, args, tid = _parse_tool_call(tc)

            if not name:
                payload = {"status": "error", "error": "tool_call sin nombre"}
                out.append(ToolMessage(tool_call_id=tid, content=_to_tool_content(payload)))
                any_emitted = True
                last_tool_name = ""
                last_tool_payload = payload
                last_tool_status = payload.get("status", "")
                continue

            if tid in already:
                log.debug("[tools] Ya existe ToolMessage para %s; se omite duplicado.", tid)
                continue

            tool = tools_by_name.get(name)
            if not tool:
                payload = {"status": "error", "error": f"Tool '{name}' no encontrada"}
                out.append(
                    ToolMessage(
                        tool_call_id=tid,
                        name=name or "unknown_tool",
                        content=_to_tool_content(payload),
                        additional_kwargs={"name": name},
                    )
                )
                any_emitted = True
                last_tool_name = name
                last_tool_payload = payload
                last_tool_status = payload.get("status", "")
                continue

            # Gating de políticas: bloquea si no se cumplen (excepto confirm_tool)
            if name != "confirm_tool":
                flags_state: List[str] = state.get("flags") or []
                ok, missing = _policies_met(tool, flags_state)
                if not ok:
                    # Respuesta estandarizada para que post_tools_update capture 'message'
                    payload = {
                        "status": "policy_blocked",
                        "message": (
                            f"No puedo ejecutar '{name}' todavía. "
                            f"Faltan precondiciones/flags: {missing or ['requisitos previos']}."
                        ),
                        "missing_flags": missing,
                        # Guía al LLM para que proponga lo que falta
                        "set_flags": ["needs_proposal"],
                    }
                    # Sugerencia concreta si es create_orden_tool
                    if name == "create_orden_tool":
                        payload["hint"] = (
                            "Antes de crear la orden, propone upsert_orden_draft_tool "
                            "para registrar servicios, fecha y hora."
                        )
                        payload["suggest_tool"] = "upsert_orden_draft_tool"

                    out.append(
                        ToolMessage(
                            tool_call_id=tid,
                            name=name,
                            content=_to_tool_content(payload),
                            additional_kwargs={"name": name},
                        )
                    )
                    any_emitted = True
                    last_tool_name = name
                    last_tool_payload = payload
                    last_tool_status = payload.get("status", "")
                    # No ejecutar la tool
                    continue

            dd = _dedupe_meta(tool)
            # ¿dedupe activado y ya hecho?
            if dd.get("enabled"):
                fp, args_norm = compute_fingerprint(name, args, dd.get("strategy"))
                if crud.already_done(
                    db,
                    tool_name=name,
                    fingerprint=fp,
                    scope=dd.get("scope", "user"),
                    user_id=user_id,
                    session_id=session_id,
                    success_statuses=dd.get("success_statuses", ["ok", "already_current"]),
                    cooldown_seconds=int(dd.get("cooldown_seconds", 0)),
                ):
                    print("YA EJECUTADO:fp")
                    payload = {
                        "status": "already_current",
                        "kind": name.replace("tool_", ""),
                        "fingerprint": fp,
                        "args_norm": args_norm,
                        "dedup": True,
                    }
                    out.append(
                        ToolMessage(
                            tool_call_id=tid,
                            name=name,
                            content=_to_tool_content(payload),
                            additional_kwargs={"name": name},
                        )
                    )
                    crud.record_success(
                        db,
                        tool_name=name,
                        fingerprint=fp,
                        status="already_current",
                        session_id=session_id,
                        user_id=user_id,
                        tool_call_id=tid,
                        result=payload,
                        args_norm=args_norm,
                    )
                    any_emitted = True
                    last_tool_name = name
                    last_tool_payload = payload
                    last_tool_status = payload.get("status", "")
                    continue

            # No hay dedupe o no estaba hecho → reservar y ejecutar
            rec, _ = crud.reserve_or_get(
                db,
                session_id=session_id,
                tool_call_id=tid,
                tool_name=name,
            )
            # Si ya estaba reservado y terminado (otro worker lo hizo), inyectamos
            if getattr(rec, "status", None) == "ok" and rec.result_json:
                try:
                    reused = json.loads(rec.result_json)
                except Exception:
                    reused = {"status": "ok", "result": rec.result_json}
                log.info("[tools] Cache hit tool=%s tid=%s", name, tid)
                out.append(
                    ToolMessage(
                        tool_call_id=tid,
                        name=name,
                        content=_to_tool_content(reused),
                        additional_kwargs={"name": name},
                    )
                )
                any_emitted = True
                last_tool_name = name
                last_tool_payload = reused
                last_tool_status = (reused.get("status") if isinstance(reused, dict) else "") or ""
                continue

            # Ejecutar la tool
            try:
                log.info("[tools] Ejecutando tool=%s tid=%s args=%s", name, tid, args)
                result = _call_tool(tool, args)
            except Exception as e:
                log.exception("[tools] Error ejecutando tool=%s tid=%s", name, tid)
                payload = {"status": "error", "error": str(e)}
                crud.finish(db, rec=rec, result=payload, status="error", user_id=user_id)
                out.append(
                    ToolMessage(
                        tool_call_id=tid,
                        name=name,
                        content=_to_tool_content(payload),
                        additional_kwargs={"name": name},
                    )
                )
                any_emitted = True
                last_tool_name = name
                last_tool_payload = payload
                last_tool_status = payload.get("status", "")
                continue

            # Guardar resultado (con fingerprint si aplica)
            if dd.get("enabled"):
                fp, args_norm = compute_fingerprint(name, args, dd.get("strategy"))
                crud.finish(db, rec=rec, result=result, status="ok", fingerprint=fp, user_id=user_id)
            else:
                crud.finish(db, rec=rec, result=result, status="ok", user_id=user_id)

            # Inyectar ToolMessage con el resultado
            out.append(
                ToolMessage(
                    tool_call_id=tid,
                    name=name,
                    content=_to_tool_content(result),
                    additional_kwargs={"name": name},
                )
            )
            any_emitted = True
            last_tool_name = name
            last_tool_payload = result
            last_tool_status = (result.get("status") if isinstance(result, dict) else "") or ""

        return {
            "messages": out,
            "pending_tool_calls": [],
            "meta": {
                "last_tool": {
                    "had_tool_messages": bool(any_emitted),
                    "last_tool_name": last_tool_name,
                    "last_tool_payload": last_tool_payload,
                    "last_tool_status": last_tool_status,
                }
            }
        }

    return _node
