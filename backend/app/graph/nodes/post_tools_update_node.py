# app/graph/nodes/post_tools_update_node.py
from __future__ import annotations
import json
from typing import cast
from app.graph.flags import VALID_FLAGS as f
from app.graph.make_tools import is_confirmed
from app.graph.utils.messages import build_why_string

"""
post_tools_update_node

Nodo responsable de:
- Trasladar el resultado de herramientas (especialmente apply_write_tool) en el estado (flags/refs).
- Inyectar tool calls “pendientes” ya confirmadas para su ejecución inmediata.
- Mantener un “fast path” cuando la llamada a tools se produjo en este mismo turno (had_tool_messages),
  y un “fallback scan” cuando hay ToolMessages posteriores al último AIMessage.

Convenciones de estado:
- state["pending_info"] puede ser:
  • None → no hay propuesta pendiente
  • {"stage": "confirm_asked", "tool": <str>, "args": <dict>} → hay propuesta de WRITE lista para confirmar
   
- flags relevantes:
  • "needs_confirmation" → el LLM debe pedir/gestionar confirmación de una propuesta WRITE en pending_info
  • "needs_params"       → faltan argumentos; el LLM debe preguntar campos (usar ask_spec si existe)
  • "needs_proposal"     → el LLM debe emitir apply_write_tool(decision="revise", tool, args) con una propuesta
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

from typing import Dict, Any, List, Optional, Tuple
from uuid import uuid4
import logging
from datetime import datetime,timezone

from langchain_core.messages import AIMessage, ToolMessage, BaseMessage

from app.graph.state.state_types import LGState
from app.graph.post_tools_handlers import POST_TOOL_HANDLERS
from app.graph.utils.confirm_flow import get_pending, canon
from copy import deepcopy
from app.utils.logger import logger      
from app.graph.state.pending_info_helpers import PendingInfo, get_pending_info, clear_pending_info_delta,set_pending_info_delta,update_pending_info_delta

#================== Helpers comunes ==================

def _payload_dict(content: Any) -> Dict[str, Any]:
    if isinstance(content, dict):
        return content
    if isinstance(content, str):
        import json, ast
        try:
            return json.loads(content)
        except Exception:
            try:
                obj = ast.literal_eval(content)
                if isinstance(obj, dict):
                    return obj
            except Exception:
                pass
        return {"status": "raw", "text": content}
    return {"status": "raw", "value": content}


def _inject_confirmed_tool(tool: str, args: Dict[str, Any],why) -> List[Dict[str, Any]]:
    logger.debug(f"Injecting confirmed tool call: {tool} with args {args}")
    return [{
        "type": "tool",
        "name": tool,
        "id": f"call_{uuid4().hex[:8]}",
        "args": canon(deepcopy(args)),
        #"why": 
    }]


def _clean_flags_after_confirm(flags: List[str]) -> List[str]:
    """Limpia flags de confirmación/parametrización tras confirmar o cancelar."""
    return [
        flag
        for flag in flags
        if flag not in (
            "confirmed",
            f.NEEDS_CONFIRMATION.value,
            "needs_params",
            "needs_proposal",
            "decision_analysis",
        )
    ]

def _confirm_acceptance_tool(flags: List[str], tool: str) -> List[str]:
    """Añade flag específico confirmed_<tool_sin_suffix> sin limpiar otros flags."""
    stripped = tool[:-5] if isinstance(tool, str) and tool.endswith("_tool") else tool
    specific_flag = f"confirmed_{stripped}"
    specific_flag_nc = f"non_confirmed_{stripped}"
    # limpiar la versión nc_ si estuviera presente
    out = [flag for flag in flags if flag != specific_flag_nc]
    if specific_flag and specific_flag not in out:
        out.append(specific_flag)

    return out
def _unconfirm_acceptance_tool(flags: List[str], tool: str) -> List[str]:
    """Añade flag específico confirmed_<tool_sin_suffix> sin limpiar otros flags."""
    stripped = tool[:-5] if isinstance(tool, str) and tool.endswith("_tool") else tool
    specific_flag = f"confirmed_{stripped}"
    specific_flag_nc = f"non_confirmed_{stripped}"
    # limpiar la versión nc_ si estuviera presente
    out = [flag for flag in flags if flag != specific_flag]
    if specific_flag_nc and specific_flag_nc not in out:
        out.append(specific_flag_nc)

    return out

    
 
def _capture_indication_from_payload(payload: Dict[str, Any],   tool_name: str):
    """Si el payload trae 'message', lo persistimos para el siguiente turno."""
    refs_n = {"last_turn_indication": None} 
    if isinstance(payload, dict) and payload.get("message"):
        refs_n["last_turn_indication"] = {
            "text": str(payload["message"]).strip(),
            "from_tool": tool_name,
            "ts": datetime.now(timezone.utc).isoformat(),
        }
    else:
        refs_n["last_turn_indication"] = None
    return refs_n


def _clear_last_turn_indication(refs: Dict[str, Any]) -> Dict[str, Any]:
    """Pone a None la indicación del turno anterior si existe."""
    refs_copy = deepcopy(refs)
    if isinstance(refs, dict) and refs.get("last_turn_indication") is not None:
        refs_copy = dict(refs_copy)
        refs_copy["last_turn_indication"] = None
    return refs_copy


def _extra_tool(
    state: LGState,
    name: str,
    flags: List[str],
    payload: Dict[str, Any],
    pending_tool_calls: List[Dict[str, Any]],
) -> tuple[List[str], Dict[str, Any], List[Dict[str, Any]], Optional[Dict[str, Any]]]:
    """
    Manejo genérico de otras tools sin particularizar por tipo de herramienta:
    No añade/normaliza argumentos según 'tool'; se limita a:
      - need_more_data  -> pasa a collecting en pending_info
      - ok,error,alredy_current: limpiar pending info y flags
      - require_confirmation: 
    """
    pending_delta = None
    p = get_pending(state) or {}
    st = (payload or {}).get("status")
    tool = (payload or {}).get("tool") or p.get("tool")
    args = (payload or {}).get("args") or p.get("args")
    missing = (payload or {}).get("missing") or []
    missing_str = "\n".join(str(x) for x in missing)
    message2 = (payload or {}).get("message") or ""
    # Normaliza ask_spec: solo construirlo si hay algo que decir; evita placeholders ":".
    ask_spec_raw = (payload or {}).get("ask_spec")
    if ask_spec_raw:
        ask_spec = ask_spec_raw
    elif message2 or missing_str:
        ask_spec = f"{message2}:{missing_str}"
    else:
        ask_spec = None
    why_dict = (state.get("refs") or{}).get("why") or {}
    refs_n = {}
    if st == "need_more_data":        
        pi: PendingInfo = cast(
        PendingInfo,
        {
            "stage": "collecting",
            "tool": tool,
            "args": canon(args),
            # campos recomendados aunque sean opcionales en el TypedDict:
            "ask_spec": ask_spec,                
            "summary": None,
            "ts": datetime.now(timezone.utc).isoformat(),
            "call_id": None,
            "message": None,
            "error_count": 0,
            "why": build_why_string(why_dict)
        },
        )
        pending_delta = set_pending_info_delta(pi)
        
    elif st in ["ok","error","already_current"]:
        pending_delta = None
        flags = _clean_flags_after_confirm(flags)
        
    elif st in ["require_confirmation"]:
        pi: PendingInfo = cast(
            PendingInfo,
            {
                "stage": "confirm_asked",
                "tool": tool,
                "args": canon(args),
                # campos recomendados aunque sean opcionales en el TypedDict:
                "ask_spec":ask_spec,                # todavía no has calculado preguntas concretas
                "summary": None,
                "ts": datetime.now(timezone.utc).isoformat(),
                "call_id": None,
                "message": None,
                 "why": build_why_string(why_dict),
                "error_count": 0,
                },
            )
        pending_delta = set_pending_info_delta(pi)
        if f.NEEDS_CONFIRMATION.value in flags:
            flags.append(f.NEEDS_CONFIRMATION.value)

    elif st in ["confirm"]:
        pi: PendingInfo = cast(
            PendingInfo,
            {
                "stage": "confirm_acceptance",
                "tool": tool,
                "args": canon(args),
                # campos recomendados aunque sean opcionales en el TypedDict:
                "ask_spec":ask_spec,                # todavía no has calculado preguntas concretas
                "summary": None,
                "ts": datetime.now(timezone.utc).isoformat(),
                "call_id": None,
                "message": None,
                 "why": build_why_string(why_dict),
                "error_count": 0,
                },
            )
        pending_delta = set_pending_info_delta(pi)
        if f.NEEDS_CONFIRMATION.value in flags:
            flags.append(f.NEEDS_CONFIRMATION.value)
        flags = _unconfirm_acceptance_tool(flags,tool)

    try:
        cap = _capture_indication_from_payload(payload,  name)
        if isinstance(cap, dict):
            refs_n.update(cap)
    except Exception:
        logger.exception("[post_tools_update][fast] capture indication failed for %s", name)
        refs_n.setdefault("last_turn_indication", None)
    
    return flags, refs_n, pending_tool_calls,pending_delta



def _pt_apply_write_tool(
    state: LGState,
    name: str,
    flags: List[str],
    payload: Dict[str, Any],
    pending_tool_calls: List[Dict[str, Any]],
    message: str="",
) -> tuple[List[str], Dict[str, Any], List[Dict[str, Any]]]:
    """
    Manejo de la respuesta de apply_write_tool y actualización de estado/flags.

    Lógica resumida (según payload.status y pending_info.stage):
    - stage confirm_asked + status confirmed_or_cancelled:
        · Inyecta la tool confirmada en pending_tool_calls.
        · Limpia pending_info y flags relacionados.
    - stage confirm_acceptance + status confirmed_or_cancelled:
        · Añade flag confirmed_<tool_sin_sufijo> y limpia pending_info/flags.
        · Marca skip_user_turn/skip_llm_pt para saltar respuesta al usuario.
    - status revised o cancelled_or_collecting con stage cancel_asked:
        · Pasa a stage collecting preservando tool/args/ask_spec/message.
    - status cancelled_or_collecting con stage confirm_asked/confirm_acceptance:
        · Limpia pending_info y flags (cancelación).
    - status error:
        · Mantiene stage/tool/args/message, incrementa NEEDS_CONFIRMATION si falta.

    Retorna: (flags_n, refs_delta, pending_tool_calls, pending_delta)
    donde:
      flags_n      → lista de flags actualizada.
      refs_delta   → solo contiene las claves nuevas/actualizadas, sin borrar refs previas.
      pending_tool_calls → lista (posiblemente modificada) de tool calls a ejecutar.
      pending_delta→ delta para pending_info (o None si no aplica).
    """
    p = get_pending(state) or {}
    st = (payload or {}).get("status")
    tool = (payload or {}).get("tool") or p.get("tool")
    args = (payload or {}).get("args") or p.get("args")
    missing = (payload or {}).get("missing") or []
    missing_str = "\n".join(str(x) for x in missing)
    message2 = (payload or {}).get("message") or ""
    ask_spec = (payload or {}).get("ask_spec")  or  f"{message2}:{missing_str}"
    pending_delta = None
    flags_n = list(flags)
    refs_n = {}

    #logger.info("PT_apply_write_tool: payload=%s tool=%s args=%s",payload,tool,args)
    why =  (payload or {}).get("why") or p.get("why")
   
    if (st == "confirmed_or_cancelled" and  p.get("stage") in [ "confirm_asked","collecting"]) : # Si venía del nodo de confirm_asked, es confirmed
        pending_tool_calls = _inject_confirmed_tool(tool, args,why)
        logger.info("post_tools_update: confirmed with explicit proposal %s %s", tool, args)
        pending_delta = clear_pending_info_delta()
        flags_n = _clean_flags_after_confirm(flags_n)

    elif (st == "confirmed_or_cancelled" and  p.get("stage") == "confirm_acceptance") : # Si venía del nodo de confirm_asked, es confirmed
        pending_delta = clear_pending_info_delta()
        logger.info("post_tools_update: confirm_acceptance %s %s", tool, args)    
        flags_n = _confirm_acceptance_tool(flags_n, tool)
        flags_n = _clean_flags_after_confirm(flags_n)
        pending_delta = clear_pending_info_delta()
        refs_n["skip_user_turn"]= True
        refs_n["skip_llm_pt"]= True

        
    elif st == "revised" or (st == "cancelled_or_collecting" and  p.get("stage") == "cancel_asked") : 

        patch = {"stage": "collecting","tool":tool, "args": args, "why": why}   
        logger.info("post_tools_update: REVISE  %s %s", tool, args)
        if ask_spec:
            patch["ask_spec"] = ask_spec
        if message:
            patch["message"] = message

         # Mantener tool si viene en payload o en pending_info
        pending_delta = update_pending_info_delta (state,**patch)
        
    elif (st == "confirmed_or_cancelled" and  p.get("stage") == "cancel_asked") or (st == "cancelled_or_collecting" and (p.get("stage") == "confirm_asked" or p.get("stage") == "confirm_acceptance")):
                                                                                     
        logger.info("post_tools_update: CANCELLED")
        flags_n = _clean_flags_after_confirm(flags_n)

        
    elif st == "error":
        patch = {"stage": p.get("stage"),"tool":tool, "args": args, "why": why}   
        if message:
            patch["message"] = message

         # Mantener tool si viene en payload o en pending_info
        pending_delta = update_pending_info_delta(state,**patch)
        
        if not f.NEEDS_CONFIRMATION.value in flags_n:
            flags_n.append(f.NEEDS_CONFIRMATION.value)

    try:
        cap = _capture_indication_from_payload(payload, name)
        if isinstance(cap, dict):
            refs_n.update(cap)
    except Exception:
        logger.exception("[post_tools_update][fast] capture indication failed for %s", name)
        refs_n.setdefault("last_turn_indication", None)


    return flags_n, refs_n, pending_tool_calls,pending_delta


def post_tools_update_node(state: LGState) -> Dict[str, Any]:
    
    # Copias mutables del estado
    flags: List[str] = list(state.get("flags") or [])
    refs = dict(state.get("refs") or {})
    refs_delta = None
    pending_tool_calls: List[Dict[str, Any]] = [] 
    flags_new = None
    # ============================== FAST PATH: had_tool_messages==================================
    ltd = state.get("meta", {}).get("last_tool", {})
    if ltd.get("had_tool_messages"):
        name = (ltd.get("last_tool_name") or "")
        payload2 = deepcopy(ltd.get("last_tool_payload", {}))
        payload = _payload_dict(ltd.get("last_tool_payload", {}))
        safe_payload = payload2   
       # safe_payload = json.loads(json.dumps(payload, default=str))
        logger.info(
            "[post_tools_update][fast] name=%s status=%s BEFORE flags=%s refs=%s,PAYLOAD:%s",
            name, (payload or {}).get("status"), flags, list(refs.keys()),safe_payload)
        

        if name == "apply_write_tool":
            flags_save , refs_delta, pending_tool_calls,pending_delta = _pt_apply_write_tool(
                state=state,
                name=name,
                flags=flags,
                payload=payload,
                pending_tool_calls=pending_tool_calls,
            )
        else:
            # Primero gestionar handler específico si existe.
            # Este ya nos devuelve flags y refs actualizados

            handler = POST_TOOL_HANDLERS.get(name)

            if handler:
                try:
                    res = handler(payload, flags, refs) or {}
                    flags_new = list(res.get("flags", flags) or flags)
                    new_refs = res.get("refs")
                    #Fusionar refs
                    if isinstance(new_refs, dict):
                        if isinstance(refs_delta, dict):
                            refs_delta.update(new_refs)
                        else:
                            refs_delta = new_refs
                    ptc = res.get("pending_tool_calls")
                    if isinstance(ptc, list) and ptc:
                        pending_tool_calls = ptc
                except Exception as e:
                    logger.exception("[post_tools_update][fast] handler error for %s: %s", name, e)
            else:
                logger.error(f"No specific handler for tool {name}")
                flags_new =list(flags)
                
                # # Mapeo genérico de errores si no hay handler específico
                # if isinstance(payload, dict) and payload.get("status") == "error":
                #     try:
                #         flags, refs = _handle_generic_tool_error(name, payload, flags, refs)
                #     except Exception:
                #         logger.exception("[post_tools_update][fast] generic error mapping failed for %s", name)

            
            # Capturar indicación genérica si la tool devolvió 'message'
             
            flags_save, refs_save, pending_tool_calls,pending_delta = _extra_tool(
                state=state,
                name=name,
                flags=flags_new,
                payload=payload,
                pending_tool_calls=pending_tool_calls)
            
            if isinstance(refs_delta, dict):
                if isinstance(refs_save, dict):
                    refs_delta.update(refs_save)
            else:
                refs_delta = refs_save
                                    


         
        meta_in = state.get("meta") or {}
        delta: Dict[str, Any] = {
            "flags": flags_save,
            "refs": refs_delta,
            # Limpia last_tool pero preserva el llm_last_tool del turno recién ejecutado
            "meta": {"last_tool": {}, "llm_last_tool": meta_in.get("llm_last_tool", {})},
        }
        if pending_tool_calls:
            delta["pending_tool_calls"] = pending_tool_calls


        if pending_delta:
            if "pending_info" in pending_delta and pending_delta["pending_info"] is None:
                delta["pending_info"] = None
            else:
                delta["pending_info"] = pending_delta

        #SOLO VIENEN pending_info en pending_delta cuando se usa clear
        #if pending_delta is not None:
        #    # pending_delta ya viene con la clave "pending_info"
        #    delta.update(pending_delta)

        logger.info(
            "[post_tools_update][fast] AFTER flags=%s refs=%s pending_tool_calls=%d",
            delta["flags"], delta["refs"], len(pending_tool_calls)
        
                )
        return delta


    # ============================== FALLBACK SCAN ===============================
    msgs: List[BaseMessage] = state.get("messages", [])
    if not msgs:

        if refs.get("last_turn_indication") is not None:
            return {"refs": None}
        return {}

    last_ai_idx: Optional[int] = None
    for i in range(len(msgs) - 1, -1, -1):
        if isinstance(msgs[i], AIMessage):
            last_ai_idx = i
            break
    if last_ai_idx is None:
        if refs.get("last_turn_indication") is not None:
            return {"refs": None}
        return {}

    tool_msgs: List[ToolMessage] = [m for m in msgs[last_ai_idx + 1:] if isinstance(m, ToolMessage)]
    if not tool_msgs:
        if refs.get("last_turn_indication") is not None:
            return {"refs":  None   }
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
        flags_deta = None
        pending_delta = None    
        if name == "apply_write_tool":
            

            flags_deta, refs_delta, ptc , pending_delta = _pt_apply_write_tool(
                state=state,
                name=name,
                flags=flags,
                payload=payload,
                pending_tool_calls=pending_tool_calls,
            )
            if isinstance(ptc, list) and ptc:
                pending_tool_calls = ptc
            
        else:
            handler = POST_TOOL_HANDLERS.get(name)
            if handler:
                try:
                    res = handler(payload, flags, refs) or {}
                    flags_new = list(res.get("flags", flags) or flags)
                    new_refs = res.get("refs")
                    if isinstance(refs_delta, dict):
                        if isinstance(new_refs, dict):
                             refs_delta.update(new_refs)
                    else: 
                        refs_delta = new_refs
                    ptc = res.get("pending_tool_calls")
                    if isinstance(ptc, list) and ptc:
                        pending_tool_calls = ptc
                except Exception as e:
                    logger.exception("[post_tools_update][scan] handler error for %s: %s", name, e)
            else:
                logger.error(f"No specific handler for tool {name}")
                flags_new =list(flags)
          
            flags_save, new_refs, pending_tool_calls,pending_delta = _extra_tool(
                state=state,
                name=name,
                flags=flags_new,
                payload=payload,
                pending_tool_calls=pending_tool_calls)
            if isinstance(pending_delta, dict):
                if isinstance(new_refs, dict):
                    refs_delta.update(pending_delta)
            else:
                refs_delta = new_refs
            
    
    meta_in = state.get("meta") or {}
    delta: Dict[str, Any] = {
        "flags": flags_save,
        "refs": refs_delta,
        # Limpia last_tool pero preserva el llm_last_tool del turno recién ejecutado
        "meta": {"last_tool": {}, "llm_last_tool": meta_in.get("llm_last_tool", {})},
    }
    if pending_tool_calls:
        delta["pending_tool_calls"] = pending_tool_calls


    if pending_delta:
        if "pending_info" in pending_delta and pending_delta["pending_info"] is None:
            delta["pending_info"] = None
        else:
            delta["pending_info"] = pending_delta
    #cambio incorrrecto
    #if pending_delta is not None:
    #    # pending_delta ya viene con la clave "pending_info"
    #    delta.update(pending_delta)

    logger.info(
        "[post_tools_update][fast] AFTER flags=%s refs=%s pending_tool_calls=%d",
        delta["flags"], list(delta["refs"].keys()), len(pending_tool_calls)
    
            )
    return delta
