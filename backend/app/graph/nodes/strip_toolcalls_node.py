from __future__ import annotations
from typing import Any, Dict, List, Set
import logging
import unicodedata
from uuid import uuid4
from copy import deepcopy

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage

from app.graph.flags import has_flag
from app.graph.utils.logger import log_messages_types
from app.graph.state_types import LGState
from app.graph.make_tools import is_confirmed
from app.utils.logger import logger
# ⬇️ helpers del flujo de confirmación
from app.graph.confirm_flow import (
    # estado/pending
    get_pending, set_pending_collecting, set_pending_confirm,
    # utilidades genéricas
    is_write_tool, validate_args_unified, build_ask_spec_from_schema, summarize_from_schema,
    canon,
    clear_pending
)

log_prefix = "STRIP"

#RESOLUCIÓN DE PRIORIDAD MEDIASNTE level y priority de los metadatatos asociados a la tool
def _prefer_prereq_write(calls: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Reordena/filtra tool_calls mínimos cuando el LLM devuelve varias WRITE a la vez, según nivel y prioridad
    
    """
    calls = list(calls or [])
    names = [c.get("name") for c in calls]

    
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


        # HELPERS INTERNOS 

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
            if dec == "":
                return "revise"
            else:
                return dec
            
        def _new_tool_id(prefix="tc"):
            return f"{prefix}_{uuid4().hex}"
        
        # CHEQUEA SI FALTAN CAMPOS O HAY ERRORES SEGÚN EL ESQUEMA

        def _check_confirm_readiness(tool, raw_args, state, name: str) -> tuple[bool,list]:
            
            outcome = validate_args_unified(tool, raw_args, state)
            
            if outcome.ok:
                logger.info(f"{log_prefix} :CONFIRM TOOL Ready: {name} args={outcome.args_norm}")
                return True ,[]
            else:
                fields_to_ask = outcome.missing if outcome.reason == "missing" else outcome.suggest_fields
                logger.info(f"{log_prefix}:CONFIRM TOOL WRITE Not Ready: {name} faltan={fields_to_ask}")
                return False ,build_ask_spec_from_schema(tool,fields_to_ask,state)

         # CORRIGE DECISIÓN DEL LLM EN FUNCIÓN DEL READYNESS Y LOS REQUERIMIENTOS DE CONFIRMACIÓN
        def  _get_new_decission( wt_name, wt_args, state, id)  : 
            
            tool = by_name.get(wt_name)
            ready, missing = _check_confirm_readiness( tool,wt_args, state, wt_name)
            # Obtenemos la decisión de entrada
            d = _decision(call)
            # Obtenemos la necesidad de confirmación de los metadatos de la tool
            logger.info("%s: Tool %s - Preparada: %s",log_prefix, wt_name, ready )
            req_conf = is_confirmed(wt_name)
            if req_conf not in {"Runtime","None","Tool"}:
                logger.info(f"{log_prefix}: Inconsistencia en {wt_name} en tipo de confimración:{req_conf} ")
            
            st=list(state.get("flags", []))
            flag_conf_required = bool("confirmation_required" in st)     
            
            logger.info(f"{log_prefix}: {wt_name} Ready:{ready}- Requires Confirm :{req_conf}, LLM decision={d}" )

            # Corregimos la decisión del LLM 
            if  ready:
                if req_conf == "Runtime":
                    if  d == "revise":
                        new_dec = "confirm"
                    else:
                        new_dec = d
                elif req_conf == "Tool": 
                    if  flag_conf_required:
                        new_dec = "confirm"
                    else:
                        new_dec = d
                else:
                    if  d == "revise" or  d== "confirm":
                        new_dec = "yes"
                    else:
                        new_dec = d
            else:
                    new_dec = "revise"

            
            return { 
                    "id": _new_tool_id(),
                    "name": "confirm_tool",
                    "args": {
                    "decision": new_dec,
                    "tool": wt_name,
                    "args": canon(wt_args)},
                    },missing

        def _process_confirm_tool(pending,call,state) ->  dict:

            # CALCULAMOs READINESS. SIEMPRE ASUMIMOS QUE LA TOOL QUE LLEGA EN CONFIRM ES LA QUE ESTÁ EN PENDING SI HAY PENDING.

            if pending.get("stage") in {"confirm","collecting","confirm_asked"}:
                wt_name = pending.get("tool")
                wt_args = pending.get("args")
            else:
                wt_name = call["args"].get("tool")
                wt_args = call["args"].get("args")
            
            id = call.get("id") 

            # Si el pending no es de la misma herramienta, mandamos directamente a confirmación
            
            if pending.get("tool"):
                if  pending.get("tool") == call["args"].get("tool") :
                    nd, missing=_get_new_decission( wt_name, wt_args, state,id) 
                    return nd

                else:
                    wtarg2 = deepcopy(wt_args)
                    wtarg2["tool"] =wt_name

                    return {
                        "id": _new_tool_id(),
                        "name": "confirm_tool",
                        "args": {
                        "decision": 'continue',
                        "args": canon(wtarg2)},                        
                        }
                    
            else:
                nd, missing= _get_new_decission( wt_name, wt_args, state,id)
                if wt_name == pending.get("tool"):
                    if nd["decision"] in ("confirm","ye2","no"):
                       set_pending_confirm(state,wt_name,wt_args,missing,"")
                    else:
                       set_pending_collecting(state,wt_name,wt_args,missing,"")
                return nd
        
        # FIN DEL BLOQUE DE HELPERS INTERNOS

        
        msgs: List[BaseMessage] = state.get("messages", [])
        if not msgs or not isinstance(msgs[-1], AIMessage):
            return {"messages": []}

        ai: AIMessage = msgs[-1]
        write_seen = False
        ignored_writes: list[dict] = []

        # 1) Calculamos la tools permitidas según el estado y preparamos variables

        allowed_tools, _, _ = get_tools_from_state(state)
        allowed_names: Set[str] = {getattr(t, "name", "") for t in allowed_tools}
        by_name: Dict[str, Any] = {getattr(t, "name", ""): t for t in allowed_tools}

        # Generamos copias de referencias y flags : REVISE

        new_refs = dict(state.get("refs", {}) or {})
        new_flags = list(state.get("flags", []) or [])

        pending = get_pending(state) or {}
        
        tcalls = ai.tool_calls or []
        logger.info (f"{log_prefix}: TOOL CALLS ORGINALES:{tcalls}")

        if not tcalls:
            logger.info(f"{log_prefix}; Sin tool_calls en el último AIMessage; nada que hacer.")
            return {"messages": []}

        # 2) Filtrado y preferencia de prerequisitos
        filtered_by_name = [tc for tc in tcalls if (tc.get("name") in allowed_names)]
        filtered_by_name = _prefer_prereq_write(filtered_by_name)
        logger.info("%s: TOOL CALLS reordenadas :%s", log_prefix, filtered_by_name)

        if not filtered_by_name:
            # NO QUEDA NINGUNA LLAMADA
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

        # 3) Si hay una pendiente, entonces esa es la única de escritura que vamos a tratar
        if pending.get("stage") in {"confirm","continue","collecting","confirm_asked"}:
            write_seen = True

        gated: List[Dict] = []

        # 4) BUCLE DE PROCESAMIENTO DE LLAMADAS A HERRAMIENTAS NO FILTRADAS
        
        gated_count = 0

        for call in filtered_by_name:
            name = call.get("name")
            
            raw_args = call.get("args", {}) or {}
            tool = by_name.get(name)
            if tool is None:
                continue

            # HERRAMIENTA DE LECTURA. SOLO SE ADMITE CONFIRM_TOOLL EN PENDING. 

            if not is_write_tool(tool):

                if name == "confirm_tool":
                       
                    if call["args"].get("tool") in allowed_names:
                        result = _process_confirm_tool(pending,call,state)
                    
                        if result:
                            write_seen = True #Estamos ya marcando una escritura
                            gated.append(result) 
                            gated_count += 1
                    else:
                        logger.info(f"{log_prefix}: CONFIRM TOOL con tool no permitida: {call["args"].get("tool")}")  
                    
                else:
                    #Si me viene lectura  distinta de confirm_tool, y hay pending, descarto la lectura 
                    if pending.get("stage"):
                        logger.info(f"{log_prefix}: READ ignorada por política 1-por-turno: {name}")
                    
                    else:
                        if call.get("name") in allowed_names and gated_count == 0:
                            gated.append(call)
                            gated_count += 1
                continue

                        
             # WRITE → Solo la primera del turno, si no hubo lanzamiento de lecturas
            if write_seen or gated_count > 0:
                ignored_writes.append({"tool": name, "args": canon(raw_args)})
                logger.info(f"{log_prefix}: WRITE ignorada por política 1-por-turno: {name}")
                continue

            write_seen = True
            res, missing = _get_new_decission(name,raw_args,state,call.get("id"))
            if res:
                logger.info(f"{log_prefix}: TOOL WRITE guiada: {name} con args={raw_args}")
                gated.append(res)
                gated_count +=1
            


        # 4) Si hay pending y no hay llamadas supervivientes, forazamos llamdada 

        if pending.get("stage") in {"confirm","collecting","confirm_asked"} and gated_count == 0  :
            
            call = { 
                        "id": pending.get("id"),
                        "name": "confirm_tool",
                        "args": {
                                "decision": "revise",
                                "tool": pending.get("tool"),
                                "args": pending.get("args"),
                                "message":"",
                        }
            }
            result= _process_confirm_tool(pending,call,state)
                  
            if result:
                write_seen = True #Estamos ya marcando una escritura
                gated.append(result) 
                gated_count += 1


        # 5) Si no hay cambios, retorna sin filtrar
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

        # 6) Reemplaza el último AIMessage con las tool_calls 'gated'
        #logger.info("MENSAJES ANTES DEL STRIP/GATING")
        #logger.info(f"Tool calls originales: {tcalls}")
        #logger.info(f"Tool calls filtradas por nombre: {filtered_by_name}")
        #logger.info(f"Tool calls finales tras gating: {gated}")

        kw = dict(ai.additional_kwargs or {})
        kw.pop("tool_calls", None)
        new_ai = AIMessage(
            content=ai.content,
            additional_kwargs=kw,
            response_metadata=getattr(ai, "response_metadata", None),
            id=getattr(ai, "id", None),
            tool_calls=gated,
        )
        if gated_count == 0:
            new_refs["runtime_message"] = "Has invocado tools no permitidas. Sigue estrictamente las políticas y propon tools permitidas o solicita la información adicioanl al usuario."
        else:
            new_refs["runtime_message"] =""
        
        delta: Dict[str, Any] = {"messages": [new_ai]}
        if new_refs != state.get("refs"):
            delta["refs"] = new_refs
        if new_flags != state.get("flags"):
            delta["flags"] = new_flags

        return delta

    return _node
