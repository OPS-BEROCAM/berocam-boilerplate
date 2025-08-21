from app.graph.state_io import to_snapshot_dict
from app.crud.session_state import crud_session_state
from app.schemas.session_state import SessionStateCreate
from app.graph.state_types import LGState
from app.graph.state_io import pack_persistent_state

def persist_node_factory():
    """
    Persistimos el snapshot del estado en tu tabla 'sesiones'.
    (Guardado de ChatMessage del bot se hará fuera o en otro nodo específico).
    """
    from app.graph.state_io import to_snapshot_dict
    from app.crud.session_state import crud_session_state
    def _persist_node(total_state: LGState) -> dict:
       
        db = total_state["runnable"]["db"]               # Session del request
        state = pack_persistent_state(total_state)
        snap = to_snapshot_dict(
        messages=state["messages"],
        memory =state.get("memory") or {}, 
        context=state.get("context"),   
        policy=state.get("policy"),
        flags=state.get("flags"),
        meta={
            "model": state.get("model_name"),
            "usage": state.get("usage"),
            "latency_ms": state.get("latency_ms"),
            "last_node": "persist",
        },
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
        print(f"Persisted state for session {state['session_id']}")
        return {}
    return _persist_node   