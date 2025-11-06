# app/graph/nodes/safe_tools_node.py
from __future__ import annotations
from uuid import uuid4
from copy import deepcopy
log_prefix = "EXEC:"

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
from app.utils.logger import logger
import uuid
import re
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional, Tuple

from langchain_core.messages import BaseMessage, AIMessage, ToolMessage, HumanMessage

from app.crud.tool_execution import crud_tool_execution as crud
from app.graph.utils.dedup import compute_fingerprint  # registry de estrategias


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
    tc = deepcopy(tc)
    logger.info(f"{log_prefix}:Tool call:{tc}",extra={"pretty":True})
    tid = tc.get("id") or tc.get("tool_call_id") or f"gen_{uuid.uuid4().hex}"
    if "function" in tc:
        fn = tc["function"] or {}
        name = fn.get("name")
        raw = fn.get("arguments") or "{}"
    else:
        name = tc.get("name")
        raw = deepcopy(tc.get("args")) or "{}"

    if isinstance(raw, str):
        try:
            args = json.loads(raw)
        except Exception:
            logger.warning("%s arguments no es JSON válido (tid=%s): %r",log_prefix, tid, raw)
            args = {}
    else:
        args = raw if isinstance(raw, dict) else {}

    return name, args, tid

def _clean_why( name, args: Dict[str, Any]) -> Any:
    
    if name != "confirm_tool":
        if isinstance(args, dict):
            args.pop("_why", None) 
            args.pop("why", None)  
            inner = args.get("args")
            if isinstance(inner, dict):
                inner.pop("_why", None)   
                inner.pop("why", None)    
                args["args"] = inner     
    return args

def _call_tool(name:str, tool: Any, args: Dict[str, Any],refs) -> Any:
    # Eliminación del why, salvo que sea confirm_tool
    
     
    args =  _clean_why(name,args)   

    logger.info(f"{log_prefix} : {args}")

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




def safe_tools_node_factory(get_tools_from_state):
    def _node(state) -> Dict[str, Any]:
        msgs: List[BaseMessage] = state.get("messages", [])
        session_id: str = str(state.get("session_id", ""))
        user_id: Optional[str] = str(state.get("user_id")) if state.get("user_id") else None

        out: List[BaseMessage] = []

        # ---------------------------------------------------------------#
        # 1) FUENTE DE TOOL_CALLS: pending_tool_calls > último AIMessage #
        # ---------------------------------------------------------------#
        pending_tool_calls = state.get("pending_tool_calls") or []

        ai: Optional[AIMessage] = None
        tool_calls_source: List[Dict[str, Any]] = []

        if pending_tool_calls:
            # Caso A: post_tools_update inyectó una WRITE confirmada 
            # Creamos un AIMessage sintético SOLO para alimentar este nodo.
            ai = AIMessage(content="", tool_calls=pending_tool_calls, id=f"synthetic_ai_{uuid4().hex[:8]}",)
            out.append(ai)
            tool_calls_source = pending_tool_calls
        else:
            # Caso B: flujo normal: tomar tool_calls del último AIMessage (sólo lectura)
            if not msgs or not isinstance(msgs[-1], AIMessage) or not (msgs[-1].tool_calls or []):
                logger.debug("%s[tools] No hay tool_calls (ni pending_tool_calls); no se ejecutan tools.",log_prefix)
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
                logger.debug("%s  Ya existe ToolMessage para %s; se omite duplicado.",log_prefix, tid)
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

            #aqui: permitir forzar ejecución saltando dedupe con flag 'force' en args
            force = False
            if isinstance(args, dict):                        
                force = bool(args.pop("force", False))        
                # limpieza defensiva por si _why/why alcanzan este punto
                args = _clean_why(name,args)
                
            dd = _dedupe_meta(tool)
            # ¿dedupe activado y ya hecho?
            if dd.get("enabled") and not force:               
                fp, args_norm = compute_fingerprint(name, args, dd.get("strategy"))
                #aqui: el dedupe solo considera 'success_statuses' (ok, already_current, etc.)
                #     -> si el último fue 'error', NO se hace skip (permitimos re-ejecución)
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
                    logger.info("%s [dedupe] skip tool=%s tid=%s fp=%s", log_prefix, name, tid, fp)  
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
                logger.info("[tools] Cache hit tool=%s tid=%s", name, tid)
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
                logger.info("%s Ejecutando tool=%s tid=%s args=%s",log_prefix, name, tid, args)
                refs = state.get("refs") or {}
                result = _call_tool(name,tool, args, refs )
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
            except Exception as e:
                logger.exception("%s Error ejecutando tool=%s tid=%s", log_prefix, name, tid)
                payload = {"status": "error", "error": str(e)}
                #aqui: registramos status='error' -> NO provocará skip en próximos turnos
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



        result = {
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
        logger.info("%s INFO LAST TOOL  :%s",log_prefix,result,extra={"pretty":True,"topic":"safe_node_results"})

        return result
    return _node
