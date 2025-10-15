# app/graph/base_graph.py
from __future__ import annotations
from typing import Dict, List
from langgraph.graph import StateGraph, END
from langgraph.prebuilt import ToolNode
from langchain_core.messages import BaseMessage, HumanMessage
from langchain_core.messages import BaseMessage, HumanMessage
from app.graph.state_types import LGState
from app.services.llm import llm, llm_summarizer
from app.services.llm_usage_collector import UsageTokenCollector  # <-- nuestro collector
from app.schemas.session_state import SessionStateCreate
from langchain.callbacks import StdOutCallbackHandler

from app.graph.nodes.llm_node import llm_node_tools_factory_true,llm_node_tools_factory_false
from app.graph.nodes.post_tools_update_node import post_tools_update_node
from app.graph.nodes.persist_node import persist_node_factory
from app.graph.nodes.strip_toolcalls_node import strip_toolcalls_node_factory
from app.graph.nodes.safe_tools_node import safe_tools_node_factory
from app.graph.nodes.summary_node import summary_node_factory
from app.graph.make_tools import make_tools

from app.graph.tools_pkg.upsert_drafts_tools import build_tools as build_draft_tools

import re
import logging
logger = logging.getLogger(__name__)
 
                                                              
def get_tools_from_state(state: LGState):
    db  = state["runnable"]["db"]
    
    # --- política efectiva (coerción defensiva) ---

    raw_policy = state.get("policy") or []
    if isinstance(raw_policy, dict):     # por si te llega {}
        effective_policy = []
    elif isinstance(raw_policy, (list, tuple, set)):
        effective_policy = list(raw_policy)
    else:
        effective_policy = []
    flags = list(state.get("flags") or [])

    """JNC 2024-06-10: Comentado porque no podemos resolver con heurísticas si el humano dijo "sí" o no.
    refs  = dict(state.get("refs") or {})
    msgs  = list(state.get("messages") or [])
    last  = msgs[-1] if msgs else None
    last_text = (getattr(last, "content", "") or "") if isinstance(last, HumanMessage) else ""

    def is_yes(text: str) -> bool:
        t = (text or "").strip().lower()
        return bool(re.search(
            r"\b(s[ií]|si|sí|confirm(o|a)|vale|ok(ay)?|de acuerdo|correct(o|a)|adelante|proced(e|er)|acepto)\b",
            t
        ))

    # Si la tool previa pidió confirmación y el humano dijo "sí", habilitamos la policy
    if ("pending_confirmation" in flags or refs.get("last_tool_status") == "require_confirmation") and is_yes(last_text):
        if "todo_reunido_y_confirmado" not in effective_policy:
            effective_policy.append("todo_reunido_y_confirmado")
    # --- política efectiva (coerción defensiva) ---
    raw_policy = state.get("policy") or []
    if isinstance(raw_policy, dict):     # por si te llega {}
        effective_policy = []
    elif isinstance(raw_policy, (list, tuple, set)):
        effective_policy = list(raw_policy)
    else:
        effective_policy = []

    flags = list(state.get("flags") or [])
    refs  = dict(state.get("refs") or {})
    msgs  = list(state.get("messages") or [])
    last  = msgs[-1] if msgs else None
    last_text = (getattr(last, "content", "") or "") if isinstance(last, HumanMessage) else ""

    def is_yes(text: str) -> bool:
        t = (text or "").strip().lower()
        return bool(re.search(
            r"\b(s[ií]|si|sí|confirm(o|a)|vale|ok(ay)?|de acuerdo|correct(o|a)|adelante|proced(e|er)|acepto)\b",
            t
        ))

    # Si la tool previa pidió confirmación y el humano dijo "sí", habilitamos la policy
    if ("pending_confirmation" in flags or refs.get("last_tool_status") == "require_confirmation") and is_yes(last_text):
        if "todo_reunido_y_confirmado" not in effective_policy:
            effective_policy.append("todo_reunido_y_confirmado")"""
    
 


    ctx = {
        "db": db,           # Session por request
        "user_id": state["user_id"],
        "session_id": state["session_id"],
        "logger": state["runnable"]["logger"],
        "empresa_id": state["empresa_id"],
        "policy":effective_policy,
        "flags":flags,
         "timezone":state["context"]["timezone"],
    }

     
    permitidas, prohibidas, mandatory = make_tools(db=ctx["db"],
                        session_id=ctx["session_id"],
                        empresa_id=ctx["empresa_id"],
                        user_id=ctx["user_id"],
                        policy=ctx["policy"],
                        flags=ctx["flags"],
                        timezone=ctx["timezone"],
                        logger = ctx["logger"])
    
    # try:
    #     draft_tools = build_draft_tools(ctx)  # usa db/empresa_id del ctx
    #     if isinstance(permitidas, dict):
    #         for t in draft_tools:
    #             name = getattr(t, "name", type(t).__name__)
    #             if name not in permitidas:
    #                 permitidas[name] = t
    #     else:
    #         # fallback si permitidas no es dict
    #         existing = {getattr(t, "name", type(t).__name__): True for t in (permitidas or [])}
    #         for t in draft_tools:
    #             name = getattr(t, "name", type(t).__name__)
    #             if name not in existing:
    #                 permitidas.append(t)
    #                 existing[name] = True
    # except Exception as e:
    #     logger.exception("No se pudieron cargar draft tools: %s", e)
    
    # vals = permitidas.values() if isinstance(permitidas, dict) and not all(isinstance(k, str) for k in permitidas) else (permitidas if not isinstance(permitidas, dict) else permitidas.keys())
    # nombres = [getattr(t, 'name', None) or getattr(t, '__name__', None) or type(t).__name__ for t in vals] if not (isinstance(permitidas, dict) and all(isinstance(k, str) for k in permitidas)) else list(vals)
   
    # # o con logger:

    return permitidas,prohibidas,mandatory

  
# Router robusto tras 'strip': prioriza la señal explícita y, si falta, cae al último AI
def _route_after_strip(state):
    
    meta = state.get("meta") or {}
    msgs= state.get("messages") or []
    if len(meta.get("pending_tool_calls",{})) > 0:
        logger.info(f"meta indicates {len(meta.get('pending_tool_calls'))} tool calls: {meta}")
        logger.info(f"Routing to tools because tool calls were made.")
        return "tools"
    last = msgs[-1] if msgs else None
    has_calls = bool(getattr(last, "tool_calls", []) or [])
    if has_calls:
        logger.info(f"Routing to tools because last message has tool calls.")
    else:
        logger.info(f"Routing to summary because no tool calls detected.")
    return "tools" if has_calls else "summary"

from langchain_core.runnables import RunnableLambda

def _route_after_post_tools_update(state: LGState) -> str:
   
    refs = state.get("refs") or {}
    p = refs.get("pending_info") or {}
 
    if state.get("pending_tool_calls"):
        return "tools"
    # Si seguimos en confirmación → volver a llm para que emita confirm_tool
    #if p.get("stage") == "confirm":
    return "llm_after_tools"
    
    # Si no hay nada pendiente → ya puedes pasar a llm_after_tools (texto final) o summary
    #return "llm_af"



import json
from pydantic import BaseModel


def build_graph( ):
    g = StateGraph(LGState)  # o tu TypedState
    g.add_node("llm", llm_node_tools_factory_true(get_tools_from_state),allow_tools=True )
    g.add_node("llm_after_tools", llm_node_tools_factory_false(get_tools_from_state),allow_tools=False )
    g.add_node("strip", strip_toolcalls_node_factory(get_tools_from_state))
    g.add_node("tools", safe_tools_node_factory(get_tools_from_state))
    g.add_node("post_tools_update", post_tools_update_node)
    g.add_node("persist", persist_node_factory())
    g.add_node("summary", summary_node_factory(keep_last=16))
    

    g.set_entry_point("llm")
    g.add_edge("llm", "strip")
    g.add_conditional_edges("strip", _route_after_strip)
   
    g.add_edge("tools", "post_tools_update")
    g.add_conditional_edges("post_tools_update", _route_after_post_tools_update)
    g.add_edge("llm_after_tools", "summary")
    g.add_edge("summary", "persist")
    g.add_edge("persist", END)

    return g.compile(checkpointer=None)
  

APP_GRAPH = build_graph()
