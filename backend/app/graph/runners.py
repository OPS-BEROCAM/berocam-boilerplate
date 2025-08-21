# app/graph/runners.py
from __future__ import annotations
from typing import Dict, Any, List, Optional
from uuid import UUID
from sqlalchemy.orm import Session
from langchain_core.messages import SystemMessage, HumanMessage
from app.graph.state_types import LGState

from app.graph.flags import derive_flags_from_db, merge_flags

from app.crud.session_state import crud_session_state
# Obtnemos los cruds necesarios

#from app.graph.tools_impl import make_tools
from app.graph.make_tools import make_tools
from app.graph.base_graph import APP_GRAPH, build_graph

from app.graph.state_io import from_snapshot_dict
from langchain.callbacks import StdOutCallbackHandler

from app.graph.utils.history import load_history_from_db, last_n, build_messages_for_llm


from app.graph.PrintToolCb import PrintToolCb  # Para debug, imprime los mensajes del grafo

def _compute_user_flags_from_db(db, user_id, session_id):
    """
    Devuelve flags derivados de BD. Implementa tus comprobaciones reales.
    """
    
    user_ok = False
    if user_id:
        user_ok = has_valid_contact(db, user_id)  # nombre+apellido_1+email registrados
    
    return {"user_data_exist": bool(user_ok)}



from langchain_core.messages import BaseMessage
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def _dbg_dump_initial(state: dict):
    msgs = state.get("messages")
    print("[DBG] initial keys:", list(state.keys()))
    if msgs is None:
        print("[DBG] messages: None")
    else:
        print("[DBG] messages len:", len(msgs))
        if msgs:
            print("[DBG] types:", [type(m).__name__ for m in msgs[:3]])
            # asegura que son BaseMessage:
            assert all(isinstance(m, BaseMessage) for m in msgs), "messages debe contener BaseMessage"



def run_turn(
    *,
    db,
    session_id,
    empresa_id,
    canal,
    user_text,
    lang="es",
    user_id=None,
    timezone=None,
    system_preamble=None,
    context_updates=None,
    policy_updates=None,
    flags_updates=None,
     

):
    """
    Ejecuta un turno de conversación:
    - Carga snapshot previo.
    - Inserta System (si es primer turno) y el HumanMessage actual.
    - Ejecuta grafo LLM⇄TOOLS hasta persist.
    - Devuelve el nuevo estado (con mensajes ya actualizados).
    """
    # 0) Cargar historial completo de BBDD y recortar ventana
    history_all = load_history_from_db(db, session_id)
    history = last_n(history_all, n=16)

    # 1) Cargar snapshot previo
    snap = crud_session_state.get_state(db, session_id)
    messages_snap, context, policy, flags, meta, memory = from_snapshot_dict(snap)
    
    rolling_summary = ((snap or {}).get("memory") or {}).get("rolling_summary", "")

    # 1.1) Construir messages que verá el LLM
    messages = build_messages_for_llm(
        system_prompt=system_preamble or "",
        rolling_summary=rolling_summary or None,
        history_msgs=history,
        user_text=user_text,
    )

    #print(f"Loaded state for session {session_id} with {(messages)} messages")

    # 2) Actualizar context/policy/flags si llega algo nuevo
    if context_updates:
        context.update(context_updates)
    if policy_updates:
        policy = policy.update(policy_updates)
    if flags_updates:
        flags  = list(set(flags) | set(flags_updates))

    # 3) Flags centralizados: BD → + overrides API
    derived = derive_flags_from_db(db, user_id=user_id, session_id=session_id)
    flags   = merge_flags(existing=flags, derived=derived, overrides=flags_updates)

    # 3) Primer turno: insertar System
    #if not messages and system_preamble:
    #    messages.append(SystemMessage(content=system_preamble))
    # 4) Añadir el mensaje del usuario
    #messages.append(HumanMessage(content=user_text))
    
    # Uso de Timezone para tools
    tz = timezone or (context.get("timezone") if 'context' in locals() else None)

    # 5) Construir tools para este turno
    print(f"Policy: {policy}, Flags: {flags}, Timezone: {tz}")

    tools,prohibidas,obligadas = make_tools(
        db=db,
        session_id=session_id,
        empresa_id=empresa_id,
        user_id=user_id,
        policy=policy,
        flags=flags,
        timezone=tz,
    )
    # 6) Construir grafo con las tools de este turno
    #graph = build_graph(db, tools,allowed_tools_fn)
    handler = StdOutCallbackHandler()
    hd2 =  PrintToolCb() # Para debug, imprime los mensajes del grafo
    # 7) Ejecutar
    #print(f"Turno {session_id} ({canal}): {messages} y context={context}, policy={policy}, flags={flags}"   )
    initial_state =LGState({
        "session_id": session_id,
        "empresa_id": empresa_id,
        "user_id": user_id,
        "canal": canal,
        "lang": lang,
        "context": context,
        "policy": policy,
        "flags": flags,
        "runnable": {"db":db,"logger":logger},
        "messages": messages,  # <- lista de BaseMessage
        "meta": meta or {},
    })
    print(f"Ejecutando turno {session_id} ({canal}): {len(messages)} mensajes, context={context}, policy={policy}, flags={flags}")
    print("[RUN] LLM window len:", len(messages))
    print("[RUN] First:", type(messages[0]).__name__)
    print("[RUN] Last:", type(messages[-1]).__name__)
    _dbg_dump_initial(initial_state)
    final_state: LGState = APP_GRAPH.invoke(
        initial_state,
        config={
            "callbacks": [handler,hd2],  # Puedes añadir más callbacks si necesitas
        }
    )
    """
    final_state: LGState = graph.invoke({
        "session_id": session_id,
        "empresa_id": empresa_id,
        "user_id": user_id,
        "canal": canal,
        "lang": lang,
        "context": context,
        "policy": policy,
        "flags": flags,
        "messages": messages,
        "meta": meta or {},},
        config = {
            "callbacks": [handler],  # Puedes añadir más callbacks si necesitas
        }
    )
    """ 
    return final_state
