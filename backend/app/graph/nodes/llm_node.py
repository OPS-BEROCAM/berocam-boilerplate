from typing import List,Dict,Callable
from langchain_core.messages import AIMessage
from app.graph.state_types import LGState
from app.services.llm import llm
from app.graph.utils.logger import log_messages_types 
from app.services.llm_usage_collector import UsageTokenCollector
from langchain_core.messages import BaseMessage
from typing import List,Union
from langchain_core.messages import BaseMessage, SystemMessage
import json,logging

#from app.graph.nodes.utils import filtered_tools  # opcional helper

from typing import Any, List, Sequence

def _render_context(ctx: dict) -> str:
    # Muestra solo lo útil
    subset = {}
    for k in ("timezone", "contact_info", "last_tool", "last_updated_at"):
        if k in ctx and ctx[k] is not None:
            subset[k] = ctx[k]
    if not subset:
        return "Contexto operativo: {}"
    return "Contexto operativo:\n" + json.dumps(subset, ensure_ascii=False)

def _upsert_dynamic_system(messages: list[BaseMessage], system: Union[str, SystemMessage], logger,tag="dyn_ctx_v1"):
    if isinstance(system, SystemMessage):
        # recrea para asegurar el tag
        new_sys = SystemMessage(
            content=system.content, 
            additional_kwargs={**(system.additional_kwargs or {}), "ctx_tag": tag},
        )
    else:
        new_sys = SystemMessage(content=system, additional_kwargs={"ctx_tag": tag})
    logger.debug("System message a añadir: %s",new_sys)
    msgs = list(messages)
    for i, m in enumerate(msgs):
        if getattr(m, "type", "") == "system" and m.additional_kwargs.get("ctx_tag") == tag:
            msgs[i] = new_sys
            return msgs

    j = 0
    while j < len(msgs) and getattr(msgs[j], "type", "") == "system":
        j += 1
    msgs.insert(j, new_sys)
    logger.debug(f"Messages nuevo:{msgs}")
    return msgs

def llm_node_factory(get_tools_from_state: Callable[[Dict[str, Any]], Any]):

    def _llm_node(state: LGState) -> dict:
        tools, no_permitidas, obligadas = get_tools_from_state(state)
        

 
        log = state["runnable"]["logger"] or logging.getLogger(__name__)
        log_messages_types(log,state)
        
        vals = tools.values() if isinstance(tools, dict) and not all(isinstance(k, str) for k in tools) else (tools if not isinstance(tools, dict) else tools.keys())
        nombres = [getattr(t, 'name', None) or getattr(t, '__name__', None) or type(t).__name__ for t in vals] if not (isinstance(tools, dict) and all(isinstance(k, str) for k in tools)) else list(vals)
        log.info(f"FLAGS:{state.get("flags")}")
        log.info("TOOLS_PERMITIDAS: %s", ", ".join(nombres))
        model = llm.bind_tools(tools) if tools else llm

        if len(state["messages"]) == 0:
            log.info("[llm_node] No messages to process, returning empty AIMessage")
        else:
            log.info("[llm_node] in= %d first= %s last= %s ",len(state["messages"]),type(state["messages"][0]).__name__, type(state["messages"][-1]).__name__)

        collector = UsageTokenCollector()
        # Importante: pasamos callbacks por config para este run
        #print(f"Running LLM with tools: {[t.name for t in tools]} and messages: {state['messages']} ")
        ctx = _render_context(state.get("context", {}))
        
        sys = SystemMessage(content=ctx) if ctx else ""
        msgs = _upsert_dynamic_system(state["messages"], sys, log) if sys  else state["messages"]
        ai_msg = model.invoke(msgs, config={"callbacks": [collector]})
        

        # Escribimos métricas y modelo en el estado
        usage = {
            "prompt_tokens": collector.prompt_tokens or None,
            "completion_tokens": collector.completion_tokens or None,
            "total_tokens": collector.total_tokens or None,
        }
        model_name = (
            collector.model_name
            or getattr(model, "model_name", None)
            or getattr(model, "deployment_name", None)
        )

        log.info("Mi contexto actual es: %s y voy a añadir %d mensajes a los %d iniciales",json.dumps(state["context"], ensure_ascii=False), 1,len(state["messages"]))

        return {
            "messages": [ai_msg],
            "usage": usage,
            "model_name": model_name,
        }
    return _llm_node
