# app/graph/base_graph.py
from __future__ import annotations
from typing import Dict, List
from langgraph.graph import StateGraph, END
from langgraph.prebuilt import ToolNode
from langchain_core.messages import BaseMessage
from app.graph.state_types import LGState
from app.services.llm import llm, llm_summarizer
from app.services.llm_usage_collector import UsageTokenCollector  # <-- nuestro collector
from app.schemas.session_state import SessionStateCreate
from langchain.callbacks import StdOutCallbackHandler

from app.graph.nodes.llm_node import llm_node_factory 
from app.graph.nodes.post_tools_update_node import post_tools_update_node
from app.graph.nodes.persist_node import persist_node_factory
from app.graph.nodes.strip_toolcalls_node import strip_toolcalls_node_factory
from app.graph.nodes.safe_tools_node import safe_tools_node_factory
from app.graph.nodes.summary_node import summary_node_factory
from app.graph.make_tools import make_tools
# tools_provider.py
def get_tools_from_state(state: LGState):
    db  = state["runnable"]["db"]
    ctx = {
        "db": db,           # Session por request
        "user_id": state["user_id"],
        "session_id": state["session_id"],
        "logger": state["runnable"]["logger"],
        "empresa_id": state["empresa_id"],
        "policy":state["policy"],
        "flags":state["flags"],
        "timezone":state["context"]["timezone"],
    }

    print(f"FLAGS:{ctx["flags"]}")
    permitidas, prohibidas, mandatory = make_tools(db=ctx["db"],
                        session_id=ctx["session_id"],
                        empresa_id=ctx["empresa_id"],
                        user_id=ctx["user_id"],
                        policy=ctx["policy"],
                        flags=ctx["flags"],
                        timezone=ctx["timezone"],
                        logger = ctx["logger"])
    
    vals = permitidas.values() if isinstance(permitidas, dict) and not all(isinstance(k, str) for k in permitidas) else (permitidas if not isinstance(permitidas, dict) else permitidas.keys())
    nombres = [getattr(t, 'name', None) or getattr(t, '__name__', None) or type(t).__name__ for t in vals] if not (isinstance(permitidas, dict) and all(isinstance(k, str) for k in permitidas)) else list(vals)
    #print("TOOLS_PERMITIDAS:", ", ".join(nombres))
    # o con logger:

    return permitidas,prohibidas,mandatory

  


def build_graph( ):
    g = StateGraph(LGState)  # o tu TypedState
    g.add_node("llm", llm_node_factory(get_tools_from_state))
    g.add_node("strip", strip_toolcalls_node_factory(get_tools_from_state))
    g.add_node("tools", safe_tools_node_factory(get_tools_from_state))
    g.add_node("post_tools_update", post_tools_update_node)
    g.add_node("persist", persist_node_factory())

    g.set_entry_point("llm")
    g.add_edge("llm", "strip")
    g.add_conditional_edges("strip", lambda s: "tools" if getattr(s["messages"][-1], "tool_calls", []) else "persist",
                            {"tools": "tools", "persist": "persist"})
    g.add_edge("tools", "post_tools_update")
    g.add_edge("post_tools_update", "llm")
    g.add_edge("persist", END)

    return g.compile(checkpointer=None)

APP_GRAPH = build_graph()
