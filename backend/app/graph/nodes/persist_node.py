from app.crud.session_state import crud_session_state
from app.schemas.session_state import SessionStateCreate
from app.graph.state.state_types import LGState
from app.graph.state.state_io import pack_persistent_state
from app.graph.utils.messages import clean_messages_for_persist

import logging, json
from app.utils.logger import logger
log_prefix = "PERSIST:"
def persist_node_factory():
    """
    Persistimos el snapshot del estado en tabla 'sesiones'.
    (Guardado de ChatMessage del bot se hará fuera o en otro nodo específico).
    """
    from app.graph.state.state_io import to_snapshot_dict
    from app.crud.session_state import crud_session_state
    def _persist_node(total_state: LGState) -> dict:
       
        db = total_state["runnable"]["db"]               # Session del request
        state = pack_persistent_state(total_state)
        msgs = state.get("messages") or []
        state["messages"] = clean_messages_for_persist(msgs)
        snap = to_snapshot_dict(
        messages=state["messages"],
        memory =state.get("memory") or {}, 
        refs =state.get("refs") or {}, 
        context=state.get("context"),   
        policy=state.get("policy"),
        flags=state.get("flags"),
        
        pending_info=state.get("pending_info") or {},
        meta={
            "model": state.get("model_name"),
            "usage": state.get("usage"),
            "latency_ms": state.get("latency_ms"),
            "last_node": "persist",
        } |  (state.get("meta") or {}),
        pending_tool_calls=state.get("pending_tool_calls") or [],
        lang=state.get("lang") or None
           
        )
        payload = SessionStateCreate(
            session_id=state["session_id"],
            empresa_id=state.get("empresa_id"),
            user_id=state.get("user_id"),
            canal=state.get("canal"),
            lang=(state.get("lang") or "es"),
            state=snap,   
        )
        crud_session_state.upsert_state(db, payload)
        logger.info("%s ESTADO: %s",log_prefix,state, extra={"pretty":True,"topic":"state_full"})
            
        return {}
        
    return _persist_node   