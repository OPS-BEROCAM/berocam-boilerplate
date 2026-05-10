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
from app.services.langfuse import build_langchain_config
import uuid
import re
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional, Tuple

from langchain_core.messages import BaseMessage, AIMessage, ToolMessage, HumanMessage, SystemMessage

from app.crud.tool_execution import crud_tool_execution as crud
from app.graph.utils.dedup import compute_fingerprint  # registry de estrategias
from app.graph.utils.messages import LLM_TOOL_CALL_PREFIX

# LLM_LAST_TOOL_META_CHANGE: import para recuperar schema por nombre de tool
from app.graph.make_tools import get_tool_by_name  # LLM_LAST_TOOL_META_CHANGE


# --- utilidades locales -----------------------------------------------

def _to_tool_content(obj: Any) -> str:
    if isinstance(obj, str):
        return obj
    try:
        return json.dumps(obj, ensure_ascii=False, default=str)
    except Exception:
        return str(obj)

def _format_tool_call_text(name: str, args: Dict[str, Any]) -> str:
    try:
        args_json = json.dumps(args, ensure_ascii=False, indent=2, default=str, sort_keys=True)
    except Exception:
        args_json = json.dumps(str(args), ensure_ascii=False)
    return f"{LLM_TOOL_CALL_PREFIX}\n{name}({args_json})"

def _tools_by_name(tools: List[Any]) -> Dict[str, Any]:
    return {t.name: t for t in tools}

def _parse_tool_call(tc: dict) -> Tuple[str, dict, str]:
    tc = deepcopy(tc)
    logger.debug(f"{log_prefix}:Tool call:{tc}", extra={"pretty": True})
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
            logger.warning("%s arguments no es JSON válido (tid=%s): %r", log_prefix, tid, raw)
            args = {}
    else:
        args = raw if isinstance(raw, dict) else {}

    return name, args, tid

def _clean_why(name, args: Dict[str, Any]) -> Any:
    if name != "apply_write_tool":
        if isinstance(args, dict):
            args.pop("_why", None)
            args.pop("why", None)
            inner = args.get("args")
            if isinstance(inner, dict):
                inner.pop("_why", None)
                inner.pop("why", None)
                args["args"] = inner
    return args

from typing import Any, Dict
from pydantic import BaseModel, ValidationError

def _call_tool(
    name: str,
    tool: Any,
    args: Dict[str, Any],
    refs,
    *,
    callbacks: Optional[List[Any]] = None,
    metadata: Optional[Dict[str, Any]] = None,
) -> Any:
    # Eliminación del why, salvo que sea apply_write_tool
    args = _clean_why(name, args)

    # 🔴 INYECTAMOS refs EN EL DICcionario DE ARGUMENTOS
    if refs is not None:
        # si ya existe "refs" en args, lo machacamos con el que trae el estado
        args = {**args, "refs": refs}

    logger.debug(f"{log_prefix} _call_tool name={name} args={args}")

    try:
        if hasattr(tool, "invoke"):
            # LangChain hará la validación con args_schema sobre ESTE dict (cuenta_id + refs)
            invoke_config = build_langchain_config(
                callbacks=callbacks,
                metadata=metadata,
            )
            if invoke_config:
                return tool.invoke(args, config=invoke_config)
            return tool.invoke(args)

        if hasattr(tool, "run"):
            return tool.run(**args)

        return tool(**args)

    except ValidationError as e:
        logger.error(f"{log_prefix} ValidationError en tool={name}: {e}")
        return {
            "status": "validation_error",
            "tool": name,
            "message": str(e),
        }
    except Exception as e:
        logger.exception(f"{log_prefix} Error ejecutando tool={name}")
        raise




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
    Devuelve (ok, missing_flags_de_la_conjunción más cercana).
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


# =========================
# LLM_LAST_TOOL helpers
# =========================

# LLM_LAST_TOOL_META_CHANGE: helpers para construir meta.llm_last_tool compacto (flexible y opcional)
_REDACT_KEYS = {"email", "telefono", "phone", "token", "password", "authorization", "auth", "apikey", "api_key"}  # LLM_LAST_TOOL_META_CHANGE
_LLM_LAST_TOOL_MAX_CHARS = 1200  # LLM_LAST_TOOL_META_CHANGE

# LLM_LAST_TOOL_META_CHANGE
def _truncate(s: Optional[str], n: int = 240) -> Optional[str]:
    if not s:
        return s
    return s if len(s) <= n else s[: n - 1] + "…"

# LLM_LAST_TOOL_META_CHANGE
def _redact(value: Any, key: Optional[str] = None) -> Any:
    try:
        if isinstance(key, str) and key.lower() in _REDACT_KEYS:
            return "***"
        if isinstance(value, dict):
            return {k: _redact(v, k) for k, v in value.items()}
        if isinstance(value, list):
            return [_redact(v) for v in value]
        return value
    except Exception:
        return value

# LLM_LAST_TOOL_META_CHANGE
def _fetch_schema_fields_for_tool(tool_name: str) -> List[Dict[str, Any]]:
    """
    Usa get_tool_by_name para obtener la tool y, si expone args_schema.model_json_schema(),
    devuelve una lista de fields con estructura:
      [{"name": str, "type": str, "required": bool, "description": str}, ...]
    Si no puede, devuelve [] (no inventamos).
    """
    try:
        t = get_tool_by_name(tool_name)
        if not t:
            return []
        schema_model = getattr(t, "args_schema", None)
        if schema_model and hasattr(schema_model, "model_json_schema"):
            s = schema_model.model_json_schema()
            props = (s.get("properties", {}) or {})
            req = set(s.get("required", []) or [])
            fields = []
            for k in props.keys():
                spec = props.get(k, {}) or {}
                fields.append({
                    "name": k,
                    "type": spec.get("type", "any"),
                    "required": (k in req),
                    "description": (spec.get("description") or ""),
                })
            return fields
    except Exception:
        logger.exception("%s Error recuperando schema de tool '%s'", log_prefix, tool_name)
    return []

# LLM_LAST_TOOL_META_CHANGE
def _build_args_pretty_from_fields(args: Dict[str, Any], fields: List[Dict[str, Any]], max_items: int = 10) -> List[Dict[str, Any]]:
    """
    Convierte args en una lista de items bonitos usando los 'fields' del schema.
    Si no hay fields, devuelve [] (sin inventar).
    """
    if not fields or not isinstance(args, dict):
        return []
    by_name = {f["name"]: f for f in fields if isinstance(f, dict) and "name" in f}
    out: List[Dict[str, Any]] = []
    for i, (k, v) in enumerate(args.items()):
        if i >= max_items:
            break
        f = by_name.get(k, {}) or {}
        title = f.get("description") or None
        out.append({
            "name": k,
            "value": _redact(v, k),
            "title": _truncate(title, 120) if title else None,
            "required": bool(f.get("required")),
            "type": (f.get("type") or None),
        })
    return out

# LLM_LAST_TOOL_META_CHANGE
def _build_llm_last_tool(name: str, args: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Construye bloque compacto para LLM desde el payload estándar flexible:
      - Copia SOLO si existen: status, summary, ids, changes, error
      - Añade args_pretty si se pudo obtener schema vía get_tool_by_name
      - Recorta duro si supera _LLM_LAST_TOOL_MAX_CHARS (quita args_pretty primero)
    """
    base: Dict[str, Any] = {"name": name}

    if isinstance(payload, dict):
        st = payload.get("status")
        if st:
            base["status"] = st
        # mensaje sintetizable para el usuario (aunque sea cadena vacía)
        base["message_to_user"] = payload.get("message_to_user", "")
        if payload.get("summary"):
            base["summary"] = _truncate(str(payload["summary"]), 240)
        if isinstance(payload.get("ids"), dict) and payload["ids"]:
            base["ids"] = {str(k): str(v) for k, v in payload["ids"].items() if isinstance(k, str)}
        if isinstance(payload.get("changes"), list) and payload["changes"]:
            base["changes"] = [str(x) for x in payload["changes"]][:20]
        if isinstance(payload.get("error"), dict) and payload["error"]:
            base["error"] = {k: (None if v is None else str(v)) for k, v in payload["error"].items()}

    # args_pretty desde schema (si existe)
    try:
        schema_fields = _fetch_schema_fields_for_tool(name)  # vía get_tool_by_name
        ap = _build_args_pretty_from_fields(args or {}, schema_fields or [])
        if ap:
            base["args_pretty"] = ap
    except Exception:
        logger.exception("%s Error componiendo args_pretty para tool '%s'", log_prefix, name)

    # limpiar None/vacíos y recortar
    slim = {
        k: v
        for k, v in base.items()
        if (k == "message_to_user") or v not in (None, "", [], {})
    }
    try:
        s = json.dumps(slim, ensure_ascii=False, default=str)
        if len(s) > _LLM_LAST_TOOL_MAX_CHARS:
            slim.pop("args_pretty", None)
    except Exception:
        pass
    return slim

# =========================
# LAST_TURN_INDICATION helper
# =========================

def _build_last_turn_indication(name: str, payload: Any) -> Optional[Dict[str, Any]]:
    """
    Construye un resumen legible de la última ejecución de tool para el LLM/auxiliar.
    Se apoya en:
      - payload["status"]
      - payload["summary"] (si existe)
      - payload["kind"] (si existe)
      - payload["missing"] (si existe, en need_more_data/require_fields)
    """
    if not name:
        return None

    payload_dict: Dict[str, Any] = payload if isinstance(payload, dict) else {}
    status = (payload_dict.get("status") or "").lower()
    kind = payload_dict.get("kind") or name

    msg = ""

    if status == "ok":
        if payload_dict.get("summary"):
            msg = str(payload_dict["summary"])
        else:
            msg = f"La operación '{kind}' se ha completado correctamente."
    elif status in {"need_more_data", "require_fields"}:
        missing = payload_dict.get("missing")
        if isinstance(missing, list) and missing:
            campos = ", ".join(str(x) for x in missing)
            msg = (
                f"La herramienta '{kind}' necesita más información del usuario "
                f"(campos pendientes: {campos})."
            )
        else:
            msg = f"La herramienta '{kind}' requiere más datos del usuario para continuar."
    elif status == "already_current":
        msg = (
            f"La herramienta '{kind}' indica que los datos ya estaban actualizados, "
            "no se han realizado cambios."
        )
    elif status == "error":
        err = payload_dict.get("message") or payload_dict.get("error")
        if err:
            msg = f"Se ha producido un error en '{kind}': {err}"
        else:
            msg = f"Se ha producido un error al ejecutar la herramienta '{kind}'."
    else:
        if payload_dict.get("summary"):
            msg = str(payload_dict["summary"])
        elif status:
            msg = f"La herramienta '{kind}' ha terminado con estado '{status}'."
        else:
            msg = f"Se ha ejecutado la herramienta '{kind}'."

    return {
        "text": _truncate(msg, 400),
        "from_tool": name,
        "ts": datetime.now(timezone.utc).isoformat(),
    }


def safe_tools_node_factory(get_tools_from_state):
    def _node(state) -> Dict[str, Any]:
        msgs: List[BaseMessage] = state.get("messages", [])
        session_id: str = str(state.get("session_id", ""))
        user_id: Optional[str] = str(state.get("user_id")) if state.get("user_id") else None

        out: List[BaseMessage] = []
        logger.info("%s Iniciando safe_tools_node para session_id=%s user_id=%s", log_prefix, session_id, user_id)
        logger.info("%s Iniciando safe_tools_node para pending_info=%s", log_prefix, state.get("pending_info", {}))

        # ---------------------------------------------------------------#
        # 1) FUENTE DE TOOL_CALLS: pending_tool_calls > último AIMessage #
        # ---------------------------------------------------------------#
        pending_tool_calls = state.get("pending_tool_calls") or []

        ai: Optional[AIMessage] = None
        tool_calls_source: List[Dict[str, Any]] = []

        if pending_tool_calls:
            # Caso A:    post_tools_update inyectó una WRITE confirmada
            # Creamos un AIMessage sintético SOLO para alimentar este nodo.
            ai = AIMessage(content="", tool_calls=pending_tool_calls, id=f"synthetic_ai_{uuid4().hex[:8]}",)
            out.append(ai)
            tool_calls_source = pending_tool_calls
        else:
            # Caso B: flujo normal: tomar tool_calls del último AIMessage (sólo lectura)
            if not msgs or not isinstance(msgs[-1], AIMessage) or not (msgs[-1].tool_calls or []):
                logger.debug("%s[tools] No hay tool_calls (ni pending_tool_calls); no se ejecutan tools.", log_prefix)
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
        # LLM_LAST_TOOL_META_CHANGE: también guardamos args de la última tool
        last_tool_args: Dict[str, Any] = {}  # LLM_LAST_TOOL_META_CHANGE
        tool_call_texts: List[str] = []

        for tc in tool_calls_source:
            name, args, tid = _parse_tool_call(tc)
            args_for_text = deepcopy(args) if isinstance(args, dict) else {"_raw": args}

            if not name:
                payload = {"status": "error", "error": "tool_call sin nombre"}
                out.append(ToolMessage(tool_call_id=tid, content=_to_tool_content(payload)))
                any_emitted = True
                last_tool_name = ""
                last_tool_payload = payload
                last_tool_status = payload.get("status", "")
                last_tool_args = {}  # LLM_LAST_TOOL_META_CHANGE
                continue

            if tid in already:
                logger.debug("%s  Ya existe ToolMessage para %s; se omite duplicado.", log_prefix, tid)
                continue

            tool = tools_by_name.get(name)
            if not tool:
                payload = {"status": "error", "error": f"Tool '{name}' no encontrada"}
                tool_call_texts.append(_format_tool_call_text(name, args_for_text))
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
                last_tool_args = args if isinstance(args, dict) else {}  # LLM_LAST_TOOL_META_CHANGE
                continue

            # aqui: permitir forzar ejecución saltando dedupe con flag 'force' en args
            force = False
            if isinstance(args, dict):
                force = bool(args.pop("force", False))
                # limpieza defensiva por si _why/why alcanzan este punto
                args = _clean_why(name, args)

            dd = _dedupe_meta(tool)
            # ¿dedupe activado y ya hecho?
            if dd.get("enabled") and not force:
                fp, args_norm = compute_fingerprint(name, args, dd.get("strategy"))
                # el dedupe solo considera 'success_statuses'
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
                    tool_call_texts.append(_format_tool_call_text(name, args_for_text))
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
                    last_tool_args = args if isinstance(args, dict) else {}  # LLM_LAST_TOOL_META_CHANGE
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
                tool_call_texts.append(_format_tool_call_text(name, args_for_text))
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
                last_tool_args = args if isinstance(args, dict) else {}  # LLM_LAST_TOOL_META_CHANGE
                continue

            # Ejecutar la tool
            try:
                logger.debug("%s Ejecutando tool=%s tid=%s args=%s", log_prefix, name, tid, args)
                refs = state.get("refs") or {}
                runnable_ctx = state.get("runnable") or {}
                tool_metadata = {
                    **dict(runnable_ctx.get("trace_metadata") or {}),
                    "node": "tools",
                    "tool_name": name,
                    "tool_call_id": tid,
                }
                result = _call_tool(
                    name,
                    tool,
                    args,
                    refs,
                    callbacks=runnable_ctx.get("callbacks"),
                    metadata=tool_metadata,
                )
                if isinstance(result, BaseModel):
                    # Normaliza resultados pydantic a dict para tool handlers/JSON.
                    try:
                        result = result.model_dump()
                    except Exception:
                        result = result.dict()
                    if "status" not in result:
                        result = {"status": "ok", **result}
                # Guardar resultado (con fingerprint si aplica)
                if dd.get("enabled"):
                    fp, args_norm = compute_fingerprint(name, args, dd.get("strategy"))
                    crud.finish(db, rec=rec, result=result, status="ok", fingerprint=fp, user_id=user_id)
                else:
                    crud.finish(db, rec=rec, result=result, status="ok", user_id=user_id)

                # Inyectar ToolMessage con el resultado
                tool_call_texts.append(_format_tool_call_text(name, args_for_text))
                out.append(
                    ToolMessage(
                        tool_call_id=tid,
                        name=name,
                        content=_to_tool_content(result),
                        additional_kwargs={"name": name,},
                    )
                    
                )
                any_emitted = True
                last_tool_name = name
                last_tool_payload = result
                last_tool_status = (result.get("status") if isinstance(result, dict) else "") or ""
                last_tool_args = args if isinstance(args, dict) else {}  # LLM_LAST_TOOL_META_CHANGE
            except Exception as e:
                logger.exception("%s Error ejecutando tool=%s tid=%s", log_prefix, name, tid)
                payload = {"status": "error", "error": str(e)}
                # registramos status='error' -> NO provocará skip en próximos turnos
                crud.finish(db, rec=rec, result=payload, status="error", user_id=user_id)
                tool_call_texts.append(_format_tool_call_text(name, args_for_text))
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
                last_tool_args = args if isinstance(args, dict) else {}  # LLM_LAST_TOOL_META_CHANGE
                continue

        # Resultado del nodo (namespace meta existente intacto)

        if tool_call_texts:
            for text in tool_call_texts:
                out.append(AIMessage(content=text))

        if any_emitted:
            out.append(SystemMessage(content="", additional_kwargs={"strip_now": True}))

        # Asegurar message_to_user en el payload de la última tool
        if isinstance(last_tool_payload, dict) and "message_to_user" not in last_tool_payload:
            last_tool_payload = dict(last_tool_payload)
            last_tool_payload["message_to_user"] = ""

        # --- META: last_tool + llm_last_tool (compacto para el LLM) ---
        meta_result: Dict[str, Any] = {
            "last_tool": {
                "had_tool_messages": bool(any_emitted),
                "last_tool_name": last_tool_name,
                "last_tool_payload": last_tool_payload,
                "last_tool_status": last_tool_status,
                "last_tool_args": last_tool_args or {},
                "message_to_user": last_tool_payload["message_to_user"]
            }
        }
        
        # LLM_LAST_TOOL_META_CHANGE: añadimos meta.llm_last_tool (compacto para LLM, no rompemos el namespace actual)
        try:
            if any_emitted and last_tool_name:
                payload_dict = last_tool_payload if isinstance(last_tool_payload, dict) else {}
                llm_last = _build_llm_last_tool(
                    name=last_tool_name,
                    args=last_tool_args or {},
                    payload=payload_dict,
                )
                if llm_last:
                    meta_result["llm_last_tool"] = llm_last
        except Exception:
            # Falla silenciosa: jamás debe romper el nodo
            logger.exception("%s Error construyendo meta.llm_last_tool", log_prefix)

        # --- REFS: resumen del último turno para el agente auxiliar ---
        refs_result: Dict[str, Any] = {}
        try:
            if any_emitted and last_tool_name:
                lti = _build_last_turn_indication(last_tool_name, last_tool_payload)
                if lti:
                    refs_result["last_turn_indication"] = lti
        except Exception:
            logger.exception("%s Error construyendo refs.last_turn_indication", log_prefix)

        # --- Resultado final del nodo ---
        result: Dict[str, Any] = {
            "messages": out,
            "pending_tool_calls": [],
            "meta": meta_result,
        }
        if refs_result:
            result["refs"] = refs_result

        logger.debug(
            "%s INFO LAST TOOL  :%s",
            log_prefix,
            result,
            extra={"pretty": True, "topic": "safe_node_results"},
        )
        
        return result
        
    return _node
