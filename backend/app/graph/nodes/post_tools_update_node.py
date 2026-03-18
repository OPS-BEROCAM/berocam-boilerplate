# app/graph/nodes/post_tools_update_node.py
from __future__ import annotations
import json
from typing import cast
from app.graph.flags import VALID_FLAGS as f
from app.graph.make_tools import is_confirmed, get_tool_by_name, get_specs_by_intent_object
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
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from langchain_core.messages import AIMessage, ToolMessage, BaseMessage, SystemMessage

from app.graph.state.state_types import LGState
from app.graph.post_tools_handlers import POST_TOOL_HANDLERS, clear_context
from app.graph.utils.confirm_flow import (
    get_pending,
    canon,
    validate_args_unified,
    build_ask_spec_from_schema,
)
from copy import deepcopy
from app.utils.logger import logger      
from app.graph.state.pending_info_helpers import PendingInfo, get_pending_info, clear_pending_info_delta,set_pending_info_delta,update_pending_info_delta

#================== Helpers comunes ==================

def _payload_dict(content: Any) -> Dict[str, Any]:
    """Devuelve un dict seguro a partir de payload o texto crudo (fallback con status='raw')."""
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
    """Construye una tool_call lista para ejecutar inmediatamente tras una confirmación."""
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


def _normalize_selected_flags(flags: List[str]) -> List[str]:
    """
    Evita inconsistencias selected/not_selected en flags.
    Si existe selected, elimina not_selected correspondiente.
    Si no existe selected, deja not_selected si estaba presente.
    """
    flags_n = list(dict.fromkeys(flags or []))
    pairs = [
        (f.ADDR_HAS_SELECTED.value, f.ADDR_NOT_SELECTED.value),
        (f.ACCOUNT_SELECTED.value, f.ACCOUNT_NOT_SELECTED.value),
        (f.ORDER_SELECTED.value, f.ORDER_NOT_SELECTED.value),
    ]
    for selected, not_selected in pairs:
        if selected in flags_n and not_selected in flags_n:
            flags_n = [fl for fl in flags_n if fl != not_selected]
    return flags_n


def _task_reset_timestamp(state: LGState) -> str:
    tz_name = (state.get("context") or {}).get("timezone") or (state.get("refs") or {}).get("timezone") or "UTC"
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = timezone.utc
    return datetime.now(tz).isoformat()


def _pop_task_reset_marker(refs_delta: Optional[Dict[str, Any]]) -> bool:
    if not isinstance(refs_delta, dict):
        return False
    if refs_delta.get("__task_reset__"):
        refs_delta.pop("__task_reset__", None)
        return True
    return False


def _build_task_reset_message(state: LGState) -> SystemMessage:
    ts = _task_reset_timestamp(state)
    content = f"[SYSTEM – TASK RESET]\n<<<TASK_CONTEXT_START:{ts}>>>"
    return SystemMessage(content=content)

def _confirm_acceptance_tool(flags: List[str], tool: str) -> List[str]:
    """Añade flag confirmed_<tool> y elimina el non_confirmed equivalente, sin tocar otros flags."""
    stripped = tool[:-5] if isinstance(tool, str) and tool.endswith("_tool") else tool
    specific_flag = f"confirmed_{stripped}"
    specific_flag_nc = f"non_confirmed_{stripped}"
    # limpiar la versión nc_ si estuviera presente
    out = [flag for flag in flags if flag != specific_flag_nc]
    if specific_flag and specific_flag not in out:
        out.append(specific_flag)

    return out
def _unconfirm_acceptance_tool(flags: List[str], tool: str) -> List[str]:
    """Marca non_confirmed_<tool> eliminando el confirmed previo, sin tocar otros flags."""
    stripped = tool[:-5] if isinstance(tool, str) and tool.endswith("_tool") else tool
    specific_flag = f"confirmed_{stripped}"
    specific_flag_nc = f"non_confirmed_{stripped}"
    # limpiar la versión nc_ si estuviera presente
    out = [flag for flag in flags if flag != specific_flag]
    if specific_flag_nc and specific_flag_nc not in out:
        out.append(specific_flag_nc)

    return out

    
 
def _capture_indication_from_payload(payload: Dict[str, Any],   tool_name: str):
    """Persistir en refs.last_turn_indication un texto útil devuelto por la tool."""
    refs_n: Dict[str, Any] = {}
    if isinstance(payload, dict):
        raw_text = (
            payload.get("message")
            or payload.get("summary")
            or payload.get("message_to_user")
        )
        if raw_text:
            refs_n["last_turn_indication"] = {
                "text": str(raw_text).strip(),
                "from_tool": tool_name,
                "ts": datetime.now(timezone.utc).isoformat(),
            }
    return refs_n


def _extract_help_contact_from_state(state: LGState) -> Optional[str]:
    """
    Obtiene un contacto para help_request desde refs.user_ctx.
    Mantiene el mismo criterio actual del nodo para evitar cambios de comportamiento.
    """
    user_ctx = (state.get("refs") or {}).get("user_ctx") or {}
    if not isinstance(user_ctx, dict):
        return None
    for key in (
        "contacto",
        "email",
        "correo",
        "mail",
        "telefono",
        "tel",
        "telefono_contacto",
    ):
        value = user_ctx.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _get_tipo_operacion( state: LGState,name: str):
    """Determina si la tool coincide con el main_flow para decidir post_act (ayuda vs sin ayuda)."""

    meta = state.get("meta") or {}
    mainflow = (state.get("refs") or {}).get("main_flow") or ""
    tool = get_tool_by_name(name)
    intent_object = getattr(tool, "metadata", {}).get("intent_object") if tool else None
    logger.info(f"Tipo de operación: intent_object={intent_object} mainflow={mainflow} de {tool}")
    if (intent_object == mainflow)  : 
       #Si la última tool coincide con main_flow, es tool final, hay que ofrecer ayuda
       return "operacion_con_ayuda"
    else:
       #No es tool final, hay que continuar sin ayuda  
       return "operacion_sin_ayuda"
    
    
def _extra_tool(
    state: LGState,
    name: str,
    flags: List[str],
    payload: Dict[str, Any],
    pending_tool_calls: List[Dict[str, Any]],
) -> tuple[List[str], Dict[str, Any], List[Dict[str, Any]], Optional[Dict[str, Any]]]:
    """
    Manejo genérico para tools (no apply_write_tool):
      - need_more_data → pasa a pending_info.stage=collecting con ask_spec/message existentes.
      - ok/error/already_current → limpia pending_info y flags de confirmación/params.
      - require_confirmation → crea pending_info.stage=confirm_asked y activa confirmation flow.
      - confirm → crea pending_info.stage=confirm_acceptance (solo acceptance).
    Devuelve flags, refs_delta, pending_tool_calls y pending_delta.
    """

    
    pending_delta = None
   
    p = get_pending(state) or {}
    st = (payload or {}).get("status")
    meta_last = (state.get("meta") or {}).get("last_tool") or {}
    last_tool_args = meta_last.get("last_tool_args") if isinstance(meta_last, dict) else None

    tool = (payload or {}).get("tool") or p.get("tool") or name
    tipo_op = _get_tipo_operacion(state,tool)
    args = (payload or {}).get("args")
    if args is None:
        args = p.get("args")
    if args is None and isinstance(last_tool_args, dict):
        args = last_tool_args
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
    tool_obj = get_tool_by_name(tool) if tool else None
    intent_object = getattr(tool_obj, "metadata", {}).get("intent_object") if tool_obj else None
    is_crear_respuesta = intent_object == "crear:respuesta"
    is_help_request = intent_object == "crear:solicitud_ayuda"
    if tool_obj:
        outcome = validate_args_unified(tool_obj, args or {}, state)
        if st == "need_more_data":
            # Para errores de negocio (p.ej. zona no reconocida), prioriza lo que ya
            # devolvió la tool en payload (message/missing/ask_spec) y solo usa schema
            # como fallback si no hay ask_spec.
            if not ask_spec and not outcome.ok:
                ask_spec = build_ask_spec_from_schema(tool_obj, outcome, state)
        elif outcome.ok:
            ask_spec = None
        else:
            ask_spec = build_ask_spec_from_schema(tool_obj, outcome, state)
    why_dict = (state.get("refs") or{}).get("why") or {}
    refs_n = {}
    refs_n["skip_user_turn"] =False
    refs_n["skip_llm_pt"]= False
    refs_n["llm_post_act"]= "error"  
    needs_human = bool((payload or {}).get("needs_human"))
    help_request_summary = (payload or {}).get("help_request_summary")
    help_request_msg = (
        (payload or {}).get("message_to_user")
        or (payload or {}).get("message")
        or "No pude completar la operación automáticamente y voy a derivar tu caso a una persona."
    )
    
    if st == "need_more_data":        
        pi: PendingInfo = cast(
        PendingInfo,
        {
            "stage": "collecting",
            "tool": tool,
            "args": canon(args),
            # campos recomendados aunque sean opcionales en el TypedDict:
            "ask_spec": ask_spec,                
            # "summary": None,
            "ts": datetime.now(timezone.utc).isoformat(),
            "call_id": None,
            "message": None,
            "error_count": 0,
            "why": build_why_string(why_dict)
        },
        )
        pending_delta = set_pending_info_delta(pi)
        refs_n["llm_post_act"]="collecting"
        refs_n["skip_user_turn"]= False
    elif st in ["ok","error","already_current"]:
        pending_delta = None
        flags = _clean_flags_after_confirm(flags)
        if st == "error":
            if needs_human:
                help_tool_name: Optional[str] = None
                try:
                    specs = get_specs_by_intent_object("crear:solicitud_ayuda")
                    if specs:
                        help_tool_name = specs[0].name
                except Exception:
                    logger.exception("No se pudo resolver tool de solicitud de ayuda por intent_object")
                summary = (
                    str(help_request_summary).strip()
                    if isinstance(help_request_summary, str) and help_request_summary.strip()
                    else "Intervención manual requerida para completar la operación."
                )
                contacto = _extract_help_contact_from_state(state)
                help_args = {
                    "summary": summary,
                    "kind": "bot_issue",
                    "message_to_user": str(help_request_msg),
                }
                if contacto:
                    help_args["contacto"] = contacto
                if help_tool_name:
                    pending_tool_calls = _inject_confirmed_tool(
                        help_tool_name,
                        help_args,
                        build_why_string(why_dict),
                    )
                    pending_delta = clear_pending_info_delta()
                    refs_n["llm_post_act"] = "operacion_con_ayuda"
                    refs_n["skip_user_turn"] = False
                else:
                    refs_n["llm_post_act"] = "error"
                    refs_n["skip_user_turn"] = False
            else:
                refs_n["llm_post_act"]="error"
                refs_n["skip_user_turn"]= False
        else:
            if is_help_request:
                refs_n["llm_post_act"] = "operacion_con_ayuda"
                refs_n["skip_user_turn"] = False
                refs_n["main_flow"] = "determinar:procedimiento"
                refs_n["main_flow_candidate"] = "determinar:procedimiento"
            elif is_crear_respuesta:
                refs_n["llm_post_act"] = "operacion_con_ayuda"
                refs_n["skip_user_turn"] = False
            elif tipo_op == "operacion_con_ayuda":
                refs_n["llm_post_act"]= "operacion_con_ayuda"
                refs_n["skip_user_turn"]= False
                refs_n["main_flow"]= "determinar:procedimiento"
                refs_n["main_flow_candidate"] = "determinar:procedimiento"
            else:
                refs_n["llm_post_act"]= "operacion_sin_ayuda"
                skip_user = True
                if tool == "actualizar_refs_tool":
                    changes = (args or {}).get("changes") or []
                    for ch in changes:
                        if isinstance(ch, dict) and ch.get("main_flow") == "determinar:procedimiento":
                            skip_user = False
                            break
                refs_n["skip_user_turn"]= skip_user
                payload_selected_ctx = (payload or {}).get("selected_ctx")
                payload_args_norm = (payload or {}).get("args_norm") or {}
                args_dict = args if isinstance(args, dict) else {}
                is_select_intent = (
                    isinstance(intent_object, str)
                    and intent_object.startswith("seleccionar:")
                )
                has_selection_id = any(
                    isinstance(k, str) and k.endswith("_id") and bool(v)
                    for k, v in payload_args_norm.items()
                ) or any(
                    isinstance(k, str) and k.endswith("_id") and bool(v)
                    for k, v in args_dict.items()
                )
                is_selection_update = bool(payload_selected_ctx) or (
                    is_select_intent and has_selection_id
                )
                if skip_user and (tool == "actualizar_refs_tool" or is_selection_update):
                    refs_n["skip_llm_pt"] = True
    

    elif st in ["require_confirmation"]:
        pi: PendingInfo = cast(
            PendingInfo,
            {
            "stage": "confirm_asked",
            "tool": tool,
            "args": canon(args),
            # campos recomendados aunque sean opcionales en el TypedDict:
            # "summary": None,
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
        refs_n["llm_post_act"]="confirm_asked"
        refs_n["skip_user_turn"]= False
    elif st in ["confirm"]:
        pi: PendingInfo = cast(
            PendingInfo,
            {
            "stage": "confirm_acceptance",
            "tool": tool,
            "args": canon(args),
            # campos recomendados aunque sean opcionales en el TypedDict:
            # "summary": None,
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
        refs_n["llm_post_act"]="confirm_acceptance"
        refs_n["skip_user_turn"]= False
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
    Gestiona estados de apply_write_tool según payload.status + pending_info.stage:
      - confirmed_or_cancelled_or_confirm_acceptance:
          · confirm_asked/collecting → inyecta tool confirmada, limpia flags/pending.
          · cancel_asked → cancela y limpia.
          · confirm_acceptance → marca confirmed_<tool>, limpia y puede saltar respuesta.
      - cancelled_or_collecting_or_cancel_asked:
          · cancel_asked → vuelve a collecting.
          · confirm_acceptance → pasa a cancel_asked.
          · confirm_asked → cancela y limpia.
      - revised → pasa a collecting guardando ask_spec/message.
      - confirm_asked / cancel_asked → actualiza pending a esos stages.
      - error → conserva propuesta, añade NEEDS_CONFIRMATION.
    Devuelve flags nuevos, refs_delta, pending_tool_calls y pending_delta.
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
    refs_n["skip_user_turn"] =False
    refs_n["skip_llm_pt"]= False
    refs_n["llm_post_act"]= "error"  

    tipo_op = _get_tipo_operacion(state,tool)

    # Recalcular ask_spec con validación real para evitar opcionales no requeridos
    tool_obj = get_tool_by_name(tool) if tool else None
    if tool_obj:
        outcome = validate_args_unified(tool_obj, args or {}, state)
        if outcome.ok:
            ask_spec = None
        else:
            ask_spec = build_ask_spec_from_schema(tool_obj, outcome, state)

    def _set_error(p,tool,args,why,message):
        patch = {"stage": p.get("stage"),"tool":tool, "args": args, "why": why}   
        if message:
            patch["message"] = message

         # Mantener tool si viene en payload o en pending_info
        return update_pending_info_delta(state,**patch)
        

    #logger.info("PT_apply_write_tool: payload=%s tool=%s args=%s",payload,tool,args)
    why =  (payload or {}).get("why") or p.get("why")
   
    if st == "confirmed_or_cancelled_or_confirm_acceptance" :
        #Confirmfación caso no Acceptance(c1 - None, c2 - Runtime)    
        if  p.get("stage") in [ "confirm_asked","collecting"] : # Si venía del nodo de confirm_asked, es confirmed
            pending_tool_calls = _inject_confirmed_tool(tool, args,why)
            logger.info("post_tools_update: confirmed with explicit proposal %s %s", tool, args)
            pending_delta = clear_pending_info_delta()
            flags_n = _clean_flags_after_confirm(flags_n)
            #_, flags_n, reset_refs = clear_context(flags_n)
            #refs_n.update(reset_refs)
            #refs_n["llm_post_act"]= "operacion"
             
           
        #Cancelación (C3 - Cancelación)
        elif p.get("stage") == "cancel_asked":
            pending_delta = clear_pending_info_delta()
            logger.info("post_tools_update: CANCELLED")
            flags_n = _clean_flags_after_confirm(flags_n)
            _, flags_n, reset_refs = clear_context(flags_n)
            refs_n.update(reset_refs)
            refs_n["llm_post_act"]= "cancelled"
            refs_n["main_flow"] = "determinar:procedimiento"
            refs_n["main_flow_candidate"] = "determinar:procedimiento"
            refs_n["skip_user_turn"]= False
        
        #Confirmación en caso Acceptance (C4 - Accptance)
        elif p.get("stage") == "confirm_acceptance" : # Si venía del nodo de confirm_acceptance es confirmed
            pending_delta = clear_pending_info_delta()
            logger.info("post_tools_update: confirm_acceptance %s %s", tool, args)    
            flags_n = _confirm_acceptance_tool(flags_n, tool)
            flags_n = _clean_flags_after_confirm(flags_n)
            pending_delta = clear_pending_info_delta()
            refs_n["skip_user_turn"]= True
            refs_n["skip_llm_pt"]= True
            if tipo_op == "operacion_con_ayuda":
                refs_n["llm_post_act"]= "operacion_con_ayuda"
                refs_n["skip_user_turn"]= False
                refs_n["skip_llm_pt"]= False
                refs_n["main_flow"]= "determinar:procedimiento"
 
        else: 
            pending_delta =  _set_error(p,tool,args,why,message)
            if not f.NEEDS_CONFIRMATION.value in flags_n:
                flags_n.append(f.NEEDS_CONFIRMATION.value)
            refs_n["llm_post_act"]= "error"
            refs_n["skip_user_turn"]= False  

    elif st == "cancelled_or_collecting_or_cancel_asked" :
        #c6: Usuario dice no a cancelación
        if p.get("stage") == "cancel_asked" : 
            patch = {"stage": "collecting","tool":tool, "args": args, "why": why}   
            logger.info("post_tools_update: REVISE  %s %s", tool, args)
            if message:
                patch["message"] = message
            # Mantener tool si viene en payload o en pending_info
            pending_delta = update_pending_info_delta (state,**patch)
            refs_n["llm_post_act"]= "collecting"
            refs_n["skip_user_turn"]= False
        #cc7: Usuario dice no a aceptaciónn
        elif p.get("stage") == "confirm_acceptance":
            patch = {"stage": "cancel_asked","tool":tool, "args": args, "why": why}   
            if message:
                patch["message"] = message
            # Mantener tool si viene en payload o en pending_info
            pending_delta = update_pending_info_delta (state,**patch)
            refs_n["llm_post_act"]= "cancel_asked"
            refs_n["skip_user_turn"]= False
        #c8: Usuario dice no a confirmación
        elif p.get("stage") == "confirm_asked":
            pending_delta = clear_pending_info_delta()
            logger.info("post_tools_update: CANCELLED")
            flags_n = _clean_flags_after_confirm(flags_n)
            _, flags_n, reset_refs = clear_context(flags_n)
            refs_n.update(reset_refs)
            refs_n["llm_post_act"]= "cancelled"  
            refs_n["main_flow"] = "determinar:procedimiento"
            refs_n["main_flow_candidate"] = "determinar:procedimiento"
            refs_n["skip_user_turn"]= False
        #c9b: Usuario dice no estando en collecting (salida/cancelación)
        elif p.get("stage") == "collecting":
            pending_delta = clear_pending_info_delta()
            logger.info("post_tools_update: CANCELLED (from collecting)")
            flags_n = _clean_flags_after_confirm(flags_n)
            _, flags_n, reset_refs = clear_context(flags_n)
            refs_n.update(reset_refs)
            refs_n["llm_post_act"] = "cancelled"
            refs_n["main_flow"] = "determinar:procedimiento"
            refs_n["main_flow_candidate"] = "determinar:procedimiento"
            refs_n["skip_user_turn"] = False

        else:
            pending_delta =  _set_error(p,tool,args,why,message)
            if not f.NEEDS_CONFIRMATION.value in flags_n:
                flags_n.append(f.NEEDS_CONFIRMATION.value)
            refs_n["llm_post_act"]= "error"  
            refs_n["skip_user_turn"]= False

    #Estado final COLLECTING
    elif st == "revised"  : 
         #c9 yy c10
        patch = {"stage": "collecting","tool":tool, "args": args, "why": why}   
        logger.info("post_tools_update: REVISE  %s %s", tool, args)
        if ask_spec:
            patch["ask_spec"] = ask_spec
        if message:
            patch["message"] = message
        refs_n["llm_post_act"]= "collecting"
        refs_n["skip_user_turn"]= False
         # Mantener tool si viene en payload o en pending_info
        pending_delta = update_pending_info_delta (state,**patch)
        #Estado final COLLECTING
    elif st == "confirm_asked"  : 
        #C11
        patch = {"stage": "confirm_asked","tool":tool, "args": args, "why": why}   
        logger.info("post_tools_update: REVISE  %s %s", tool, args)
        if message:
            patch["message"] = message
        refs_n["llm_post_act"]= "confirm_asked"
         # Mantener tool si viene en payload o en pending_info
        pending_delta = update_pending_info_delta (state,**patch)   
        refs_n["skip_user_turn"]= False

    elif st == "acceptance_asked":
        patch = {"stage": "confirm_acceptance", "tool": tool, "args": args, "why": why}
        logger.info("post_tools_update: ACCEPTANCE  %s %s", tool, args)
        if message:
            patch["message"] = message
        refs_n["llm_post_act"] = "confirm_acceptance"
        pending_delta = update_pending_info_delta(state, **patch)
        refs_n["skip_user_turn"] = False

    elif st == "cancel_asked"  : 
        #C12
        patch = {"stage": "cancel_asked","tool":tool, "args": args, "why": why}   
        logger.info("post_tools_update: REVISE  %s %s", tool, args)
        if message:
            patch["message"] = message
        refs_n["llm_post_act"]= "cancel_asked"
         # Mantener tool si viene en payload o en pending_info
        pending_delta = update_pending_info_delta (state,**patch)   
        refs_n["skip_user_turn"]= False
          

          
    elif st == "error":
        pending_delta =  _set_error(p,tool,args,why,message)
        if not f.NEEDS_CONFIRMATION.value in flags_n:
            flags_n.append(f.NEEDS_CONFIRMATION.value)
        refs_n["llm_post_act"]= "error"  
        refs_n["skip_user_turn"]= False

    try:
        cap = _capture_indication_from_payload(payload, name)
        if isinstance(cap, dict):
            refs_n.update(cap)
    except Exception:
        logger.exception("[post_tools_update][fast] capture indication failed for %s", name)
        refs_n.setdefault("last_turn_indication", None)


    return flags_n, refs_n, pending_tool_calls,pending_delta


def post_tools_update_node(state: LGState) -> Dict[str, Any]:
    """
    Nodo que consolida la salida de tools en el estado global.

    Flujo:
      1) Fast path si meta.last_tool.had_tool_messages: procesa la última tool
         (apply_write_tool con _pt_apply_write_tool o handler específico) y
         fusiona flags/refs/pending_tool_calls.
      2) Si no hubo tools en el turno, busca ToolMessages después del último
         AIMessage y aplica la misma lógica en orden.
    Retorna un delta con mensajes inyectados, flags, refs y pending_info actualizado.
    """
    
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
            "flags": _normalize_selected_flags(flags_save),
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

        if _pop_task_reset_marker(refs_delta):
            delta["messages"] = [_build_task_reset_message(state)]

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
        flags_delta = None
        pending_delta = None    
        if name == "apply_write_tool":
            

            flags_delta, refs_delta, ptc , pending_delta = _pt_apply_write_tool(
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
            
            
            if isinstance(new_refs, dict):
                if isinstance(refs_delta, dict):
                    refs_delta.update(new_refs)
                else:
                    refs_delta = new_refs
            
    
    meta_in = state.get("meta") or {}
    delta: Dict[str, Any] = {
        "flags": _normalize_selected_flags(flags_save),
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

    if _pop_task_reset_marker(refs_delta):
        delta["messages"] = [_build_task_reset_message(state)]
    
    logger.info(
        "[post_tools_update][fast] AFTER flags=%s refs=%s pending_tool_calls=%d",
        delta["flags"], list(delta["refs"].keys()), len(pending_tool_calls)
    
            )
    return delta
