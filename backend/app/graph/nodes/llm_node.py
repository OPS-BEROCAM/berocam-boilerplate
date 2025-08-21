from typing import List,Dict,Callable
from langchain_core.messages import AIMessage
from app.graph.state_types import LGState
from app.services.llm import llm
from app.services.llm_usage_collector import UsageTokenCollector
from langchain_core.messages import BaseMessage

#from app.graph.nodes.utils import filtered_tools  # opcional helper

from typing import Any, List, Sequence


def llm_node_factory(get_tools_from_state: Callable[[Dict[str, Any]], Any]):

    def _llm_node(state: LGState) -> dict:
        tools, no_permitidas, obligadas = get_tools_from_state(state)
        
        model = llm.bind_tools(tools) if tools else llm
        if len(state["messages"]) == 0:
            print("[llm_node] No messages to process, returning empty AIMessage")
        else:
            print(f"[llm_node] in={len(state["messages"])} first={type(state["messages"][0]).__name__} last={type(state["messages"][-1]).__name__}")

        collector = UsageTokenCollector()
        # Importante: pasamos callbacks por config para este run
       # print(f"Running LLM with tools: {[t.name for t in tools]} and messages: {state['messages']} ")
        ai_msg = model.invoke(state["messages"], config={"callbacks": [collector]})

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
        return {
            "messages": [ai_msg],
            "usage": usage,
            "model_name": model_name,
        }
    return _llm_node
