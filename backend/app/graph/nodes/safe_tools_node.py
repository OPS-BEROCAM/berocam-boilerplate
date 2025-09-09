# app/graph/nodes/safe_tools_node.py
from __future__ import annotations
from app.graph.utils.logger import log_messages_types   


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
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional, Tuple

from langchain_core.messages import BaseMessage, AIMessage, ToolMessage

from app.crud.tool_execution import crud_tool_execution as crud
from app.graph.utils.dedup import compute_fingerprint  # registry de estrategias

log = logging.getLogger(__name__)

import json, dataclasses, uuid, decimal
from datetime import datetime, date

def _json_default(o: Any):
    if isinstance(o, (datetime, date)):
        return o.isoformat()
    if isinstance(o, (uuid.UUID, decimal.Decimal)):
        return str(o)
    if dataclasses.is_dataclass(o):
        return dataclasses.asdict(o)
    # Pydantic v2
    try:
        from pydantic import BaseModel  # type: ignore
        if isinstance(o, BaseModel):
            return o.model_dump(exclude_none=True)
    except Exception:
        pass
    return str(o)

def _normalize_tool_output(raw: Any) -> Tuple[str, Dict[str, Any]]:
    """
    Devuelve:
      - content: string para ToolMessage.content (sin _state)
      - context: dict extraído de raw['_state']['context'] si existe
    """
    context: Dict[str, Any] = {}

    # Caso dict: extraemos _state.context y limpiamos _state del contenido
    if isinstance(raw, dict):
        st = raw.get("_state")
        if isinstance(st, dict):
            ctx = st.get("context")
            if isinstance(ctx, dict):
                # Limpia None para no ensuciar el prompt
                context = {k: v for k, v in ctx.items() if v is not None}

        safe = {k: v for k, v in raw.items() if k != "_state"}
        try:
            content = json.dumps(safe, ensure_ascii=False, default=_json_default)
        except Exception:
            content = str(safe)
        return content, context

    # Colecciones comunes
    if isinstance(raw, (list, tuple, set)):
        try:
            content = json.dumps(list(raw), ensure_ascii=False, default=_json_default)
        except Exception:
            content = str(list(raw))
        return content, context

    # Bytes -> utf-8
    if isinstance(raw, (bytes, bytearray)):
        try:
            return bytes(raw).decode("utf-8", errors="replace"), context
        except Exception:
            return str(raw), context

    # Dataclass
    if dataclasses.is_dataclass(raw):
        data = dataclasses.asdict(raw)
        content = json.dumps(data, ensure_ascii=False, default=_json_default)
        return content, context

    # Pydantic v2 (por si llega crudo)
    try:
        from pydantic import BaseModel  # type: ignore
        if isinstance(raw, BaseModel):
            data = raw.model_dump(exclude_none=True)
            content = json.dumps(data, ensure_ascii=False, default=_json_default)
            return content, context
    except Exception:
        pass

    # Fallback genérico
    try:
        content = json.dumps(raw, ensure_ascii=False, default=_json_default)
    except Exception:
        content = str(raw)
    return content, context

def _tools_by_name(tools: List[Any]) -> Dict[str, Any]:
    """Indexa las tools por su `name` para lookups O(1)."""
    return {t.name: t for t in tools}


def _parse_tool_call(tc: dict) -> Tuple[str, dict, str]:
    """
    Retorna (name, args_dict, tool_call_id).
    Soporta formatos OpenAI (function.arguments) y genéricos (name/args).
    """
    # 1) ID / fallback
    tid = tc.get("id") or tc.get("tool_call_id") or f"gen_{uuid.uuid4().hex}"

    # 2) Nombre + args (OpenAI o genérico)
    if "function" in tc:
        fn = tc["function"] or {}
        name = fn.get("name")
        raw = fn.get("arguments") or "{}"
    else:
        name = tc.get("name")
        raw = tc.get("args") or "{}"

    # 3) Args -> dict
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
    """
    Invoca la tool respetando diferencias de versiones de LangChain:
    - v0.2+: `.invoke(dict)`
    - v0.1:  `.run(**kwargs)`
    """
    if hasattr(tool, "invoke"):
        return tool.invoke(args)
    if hasattr(tool, "run"):
        return tool.run(**args)
    return tool(**args)


def _dedupe_meta(tool_obj: Any) -> Dict[str, Any]:
    """
    Lee metadata.dedupe: True o dict.
    Campos soportados: enabled, strategy, scope, cooldown_seconds, success_statuses
    """
    md = getattr(tool_obj, "metadata", {}) or {}
    dd = md.get("dedupe")
    #Si el único metadata es un booleano
    if dd is True:
        return {
            "enabled": True,
            "strategy": "default",
            "scope": "user",
            "cooldown_seconds": 0,
            "success_statuses": ["ok", "already_current"],
        }
     #Si es un dict
    if isinstance(dd, dict):
        return {
            "enabled": bool(dd.get("enabled", True)),
            "strategy": dd.get("strategy", "default"),
            "scope": dd.get("scope", "user"),
            "cooldown_seconds": int(dd.get("cooldown_seconds", 0)),
            "success_statuses": dd.get("success_statuses", ["ok", "already_current"]),
        }
    return {"enabled": False}


def safe_tools_node_factory(get_tools_from_state):
    """
    Espera en `state`:
      - "messages": List[BaseMessage]
      - "session_id": UUID|str (para idempotencia por sesión)
      - "user_id": UUID|str (para dedupe scope="user")
    Devuelve:
      - {"messages": [ToolMessage, ...]} para que el grafo haga append.
    """
   
    _log =  log

    def _node(state: LGState) -> Dict[str, Any]:
        msgs: List[BaseMessage] = state.get("messages", [])
        session_id: str = str(state.get("session_id", ""))
        user_id: Optional[str] = str(state["user_id"]) if state.get("user_id") else None

        # 1) Último mensaje debe ser AI con tool_calls
        if not msgs or not isinstance(msgs[-1], AIMessage) or not (msgs[-1].tool_calls or []):
            _log.debug("[tools] No hay AIMessage con tool_calls; no se ejecutan tools.")
            return {"messages": []}

        ai: AIMessage = msgs[-1]
        db = state["runnable"]["db"]
        tools,no_permitidas,obligadas  = get_tools_from_state(state)
        tools_by_name = _tools_by_name(tools)        
        # 2) Evitar duplicar ToolMessage en memoria para esta tanda
        already: set[str] = set()
        for m in reversed(msgs[:-1]):
            if isinstance(m, ToolMessage):
                if m.tool_call_id:
                    already.add(m.tool_call_id)
            elif isinstance(m, AIMessage):
                break  # no cruzar el AI anterior

        out: List[ToolMessage] = []
        ctx: dict[str,Any] ={}

        # 3) Procesar tool_calls en orden
        for tc in ai.tool_calls:
            name, args, tid = _parse_tool_call(tc)

            if not name:
                out.append(ToolMessage(tool_call_id=tid, content={"status": "error", "error": "tool_call sin nombre"}))
                continue

            if tid in already:
                _log.debug("[tools] Ya existe ToolMessage para %s; se omite duplicado.", tid)
                continue

            tool =  tools_by_name.get(name)

            if not tool:
                result = {"status": "error", "error": f"Tool '{name}' no encontrada"}
                out.append(ToolMessage(tool_call_id=tid, name=name, content=result))
                continue

            # 3a) Dedupe semántico (si metadata.dedupe.enabled)
            dd = _dedupe_meta(tool)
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
                    # Inyecta ToolMessage sintético4
                    raw, ctxa = _normalize_tool_output(json.dumps(payload))
                    out.append(ToolMessage(tool_call_id=tid, name=name, content=raw))
                    ctx.update(ctxa)
                    # Y registra el hit sintético (útil para auditoría)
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
                    continue

            # 3b) Idempotencia por (session_id, tool_call_id)
            rec, _ = crud.reserve_or_get(
                db,
                session_id=session_id,
                tool_call_id=tid,
                tool_name=name,
            )

            # 3c) Si ya está 'ok' en BD → reutiliza resultado y NO ejecutes
            if getattr(rec, "status", None) == "ok" and rec.result_json:
                try:
                    reused = json.loads(rec.result_json)
                except Exception:
                    reused = {"status": "ok", "result": rec.result_json}
                _log.info("[tools] Cache hit tool=%s tid=%s", name, tid)

                raw, ctxa = _normalize_tool_output(reused)
                out.append(ToolMessage(tool_call_id=tid, name=name, content=raw))
                ctx.update(ctxa)

                
                continue

            # 3d) Ejecutar tool real
            try:
                _log.info("[tools] Ejecutando tool=%s tid=%s args=%s", name, tid, args)
                result = _call_tool(tool, args)
            except Exception as e:
                _log.exception("[tools] Error ejecutando tool=%s tid=%s", name, tid)
                result = {"status": "error", "error": str(e)}
                crud.finish(db, rec=rec, result=result, status="error", user_id=user_id)
                raw, ctxa = _normalize_tool_output(result)
                
                out.append(ToolMessage(tool_call_id=tid, name=name, content=raw))
                ctx.update(ctxa) 
               
                continue

            
            if dd.get("enabled"):
                fp, args_norm = compute_fingerprint(name, args, dd.get("strategy"))
                crud.finish(db, rec=rec, result=result, status="ok", fingerprint=fp, user_id=user_id)
            else:
                crud.finish(db, rec=rec, result=result, status="ok", user_id=user_id)

            raw, ctxa = _normalize_tool_output(result)
            log.info("MESSAGES:%s",raw)
            log.info("CONTEXT:%s",ctxa)
            out.append(ToolMessage(tool_call_id=tid, name=name, content=raw))
            ctx.update(ctxa) 

        log.info("MENSAJE:%S",out)
        log.info("Mi contexto actual es: %s y voy a añadir %d mensajes a los %d iniciales",json.dumps(ctx, ensure_ascii=False), len(out),len(state["messages"]))
        log_messages_types(log,state)
        return {"messages": out, "context":ctx}

    return _node
