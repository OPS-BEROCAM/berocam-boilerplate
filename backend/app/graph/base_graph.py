# app/graph/base_graph.py
from __future__ import annotations
from typing import Dict, List
from langgraph.graph import StateGraph, END
from langgraph.prebuilt import ToolNode
from langchain_core.messages import BaseMessage, HumanMessage
from langchain_core.messages import BaseMessage, HumanMessage
from app.graph.state.state_types import LGState
from app.services.llm import llm, llm_summarizer
from app.services.llm_usage_collector import UsageTokenCollector  # <-- nuestro collector
from app.schemas.session_state import SessionStateCreate
from langchain.callbacks import StdOutCallbackHandler
from app.core.container import get_workflow_service
from app.graph.nodes.llm_node import llm_node_tools_factory_true,llm_node_tools_factory_false, next_step_for_llm
from app.graph.nodes.post_tools_update_node import post_tools_update_node
from app.graph.nodes.persist_node import persist_node_factory
from app.graph.nodes.strip_toolcalls_node import strip_toolcalls_node_factory
from app.graph.nodes.safe_tools_node import safe_tools_node_factory
from app.graph.nodes.summary_node import summary_node_factory
from app.graph.make_tools import make_tools

from app.graph.tools_pkg.orden_upsert_tool import build_tools as build_order_tools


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

    ctx = {
        "db": db,           # Session por request
        "user_id": state["user_id"],
        "session_id": state["session_id"],
        "logger": state["runnable"]["logger"],
        "empresa_id": state["empresa_id"],
        "policy": effective_policy,
        "flags": flags,
        "timezone": (state.get("context") or {}).get("timezone"),
        "chat_mode": (state.get("context") or {}).get("chat_mode"),
    }

    permitidas, prohibidas, mandatory = make_tools(
        db=ctx["db"],
        session_id=ctx["session_id"],
        empresa_id=ctx["empresa_id"],
        user_id=ctx["user_id"],
        policy=ctx["policy"],
        flags=ctx["flags"],
        timezone=ctx["timezone"],
        logger=ctx["logger"],
        chat_mode=ctx.get("chat_mode"),
        refs=state.get("refs"),
    )


    # Filtrado por procedimiento principal (main_flow)
    refs = state.get("refs") or {}
    main_flow = refs.get("main_flow")
    svc = get_workflow_service()
    if not main_flow:
        next_step = ""
    else:
        next_step = svc.get_next_step(main_flow, ctx["flags"]) or ""
        
    det_flow = next_step  if next_step else main_flow

    def _is_allowed_for_flow(tool):
        allowed = getattr(tool, "metadata", {}) or {}
        flows = allowed.get("allowed_procedures")
        # Sin main_flow o sin lista → no filtramos
        if not det_flow or not flows:
            return True
        if (det_flow in flows) or ("*:*" in flows):
            return True
        if ":" in det_flow:
            base_flow = ":".join(det_flow.split(":")[:2])
            if f"{base_flow}:*" in flows:
                return True
        return False
    
    if det_flow:
        permitidas = [t for t in permitidas if _is_allowed_for_flow(t)]
        mandatory = [t for t in mandatory if _is_allowed_for_flow(t)]

    # Filtrado por pending_info: solo permitir la tool pendiente
    pending = state.get("pending_info") or {}
    pending_tool = pending.get("tool")
    if pending_tool:
        allow_names = {pending_tool, "apply_write_tool"}
        permitidas = [t for t in permitidas if getattr(t, "name", "") in allow_names]
        mandatory = [t for t in mandatory if getattr(t, "name", "") in allow_names]
        try:
            logger.info("[TOOLS] pending_info.tool=%s (filtro estricto)", pending_tool)
        except Exception:
            pass
    try:
        logger.info(
            "[TOOLS] main_flow=%s permitidas=%s mandatory=%s",
            det_flow,
            [getattr(t, "name", "") for t in permitidas],
            [getattr(t, "name", "") for t in mandatory],
        )
    except Exception:
        pass

    return permitidas, prohibidas, mandatory

  
# Router robusto tras 'strip': prioriza la señal explícita y, si falta, cae al último AI
def _route_after_strip(state):
    
    meta = state.get("meta") or {}
    msgs= state.get("messages") or []
    refs= state.get("refs") or {}
    pending = state.get("pending_info") or {}
    pending_stage = pending.get("stage")
    runtime_message = refs.get("runtime_message") or ""
    logger.info(
        "[ROUTE strip] pending_stage=%s pending_tool_calls=%s runtime_message=%s msgs=%s",
        pending_stage,
        len(meta.get("pending_tool_calls", {})),
        bool(runtime_message),
        len(msgs),
    )
    if len(meta.get("pending_tool_calls",{})) > 0:
        logger.info(f"meta indicates {len(meta.get('pending_tool_calls'))} tool calls: {meta}")
        logger.info(f"Routing to tools because tool calls were made.")
        return "tools"
    last = msgs[-1] if msgs else None
    has_calls = bool(getattr(last, "tool_calls", []) or [])
    if has_calls:
        logger.info(f"Routing to tools because last message has tool calls.")
    else:
        if runtime_message:
            logger.info(f"Back to llm tools filtered.")    
            return "llm"  
        else:        
            logger.info(f"Routing to summary because no tool calls detected.")
    return "tools" if has_calls else "summary"

from langchain_core.runnables import RunnableLambda

def _route_after_post_tools_update(state: LGState) -> str:
   
    refs = state.get("refs") or {}
    p = state.get("pending_info") or {}
    pending_stage = p.get("stage")
    has_pending_tool_calls = bool(state.get("pending_tool_calls"))
    skip_llm_pt = refs.get("skip_llm_pt")
    logger.info(
        "[ROUTE post_tools_update] pending_stage=%s pending_tool_calls=%s skip_llm_pt=%s",
        pending_stage,
        has_pending_tool_calls,
        skip_llm_pt,
    )
 
    if state.get("pending_tool_calls"):
        logger.info("[ROUTE post_tools_update] -> tools (pending_tool_calls)")
        return "tools"
    # Si seguimos en confirmación → volver a llm para que emita apply_write_tool
    #if p.get("stage") == "ask_confirm":
    if refs.get("skip_llm_pt") == False:
        logger.info("[ROUTE post_tools_update] -> llm_after_tools")
        return "llm_after_tools"
    else:
        logger.info("[ROUTE post_tools_update] -> summary")
        return "summary"

    # Si no hay nada pendiente → ya puedes pasar a llm_after_tools (texto final) o summary
    #return "llm_af"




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
    #g.add_edge("persist",END )
    # g.add_conditional_edges(  #evitar_rl#
    #     "persist",     lambda state: "llm" if state.get("refs", {}).get("skip_user_turn")  else END)  #evitar_rl#
    g.add_edge("persist", END)  #evitar_rl#

    #g.add_edge("persist", END)

    return g.compile(checkpointer=None)
  

APP_GRAPH = build_graph()
