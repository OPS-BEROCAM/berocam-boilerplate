# app/graph/runners.py
from __future__ import annotations
from copy import deepcopy
from langchain.callbacks import StdOutCallbackHandler
from langchain.callbacks.base import BaseCallbackHandler
from langchain_core.messages import BaseMessage, SystemMessage, HumanMessage

from typing import Dict, Any, List, Optional
from uuid import UUID
from sqlalchemy.orm import Session

from app.graph.state_types import LGState
from app.graph.utils.llm_ctx import get_user_ctx
from app.graph.utils.orders_ctx import build_orders_ctx

from app.graph.flags import derive_flags_from_db, merge_flags, VALID_FLAGS as f
from app.graph.make_tools import make_tools
from app.graph.base_graph import APP_GRAPH
from app.graph.state_io import from_snapshot_dict
from app.graph.utils.node_logger import NodeLogHandler
from app.graph.utils.history import load_history_from_db, last_n_keep_last_tools, build_messages_for_llm, build_messages_for_llm_compact,inspect_messages,debug_dump_selection
from app.graph.PrintToolCb import PrintToolCb  # Para debug, imprime los mensajes del grafo

from app.crud.session_state import crud_session_state
from app.crud.user import has_valid_contact

# Reutilizamos tools para obtener primer estado
import app.graph.tools_pkg.direcciones_tool as ADT
import app.graph.tools_pkg.cuentas_facturacion as CTF

# Control de log
import logging
from app.utils.logger import logger


def _compute_user_flags_from_db(db, user_id, session_id):
    """
    Devuelve flags derivados de BD. Implementa tus comprobaciones reales.
    """
    user_ok = False
    if user_id:
        user_ok = has_valid_contact(db, user_id)  # nombre+apellido_1+email registrados
    return {"user_data_exist": bool(user_ok)}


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


# HELPERS BÁSICOS
def _norm(s: str) -> str:
    return (s or "").strip()


def _filled(v: Any) -> bool:
    if v is None:
        return False
    if isinstance(v, str):
        return v.strip() != ""
    return bool(v)


# FUNCIÓN PRINCIPAL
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
    first_in_session=True,
):
    """
    Ejecuta un turno de conversación:
    - Carga snapshot previo.
    - Inserta System (si es primer turno) y el HumanMessage actual.
    - Ejecuta grafo LLM⇄TOOLS hasta persist.
    - Devuelve el nuevo estado (con mensajes ya actualizados).
    """

    # Cargar snapshot previo (estado serializado)
    snap = crud_session_state.get_state(db, session_id)
    messages_snap, context, policy, flags, meta, refs, memory, pdt = from_snapshot_dict(snap)
    refs_n = deepcopy(refs)

    if first_in_session:
        # No hay mensajes previos, obtener los últimos mensajes de la sesión anteorior, si es del día anterior
        history_all = load_history_from_db(db, session_id) #@ FEATURE_TO_ADD
        history = history_all
        logger.info("SNAP:%s",snap,extra={"pretty":True})
        if (snap or {}).get("memory"):
            snap["memory"] =None
    else:
        history = last_n_keep_last_tools(messages_snap,n=15)
        logger.info("REDUCCIÓN DE MENSAJES %s",debug_dump_selection(messages_snap, history))
    
    logger.info("HISTÓRICO DE MENSAJES:%s",history,extra={"pretty":True,"topic":"history"})

    # Contexto compartido para build_tools(ctx)
    ctx: Dict[str, Any] = {
            "db": db,
            "session_id": session_id,
            "empresa_id": empresa_id,
            "user_id": user_id,
            "policy": policy,
            "flags": flags,
            "timezone": timezone,
            "logger": logger,
    }

    #Obtenemos el contexgto  de usuario y lo cargamos en refs
    user_ctx = get_user_ctx(db,user_id=user_id) or {}
    refs_n.setdefault("user_ctx", {}).update(user_ctx)
    
    adt = ADT.AddressTools(ctx)
    ctf = CTF.ClienteTools(ctx)
    payload_ctf = ctf._list_clients( ) or []
    payload = adt._list_addresses() or {}
    refs_n["address_ctx"]=payload.get("address_ctx",{})
    refs_n["user_ctx"]=user_ctx
    refs_n["client_ctx"]=payload_ctf.get("client_ctx",{})

    # órdenes vigentes (no canceladas, no vencidas) con TODAS sus asignaciones futuras
    refs_n.setdefault("orders_ctx", {})
    refs_n["orders_ctx"]["orders"] = build_orders_ctx(
        db=db,
        empresa_id=str(empresa_id),
        user_id=str(user_id),
    )
        
    #rolling_summary = ((snap or {}).get("memory") or {}).get("rolling_summary", "")
    rolling_summary = ""

    # Construir messages que verá el LLM
    messages  = build_messages_for_llm(
         system_prompt=system_preamble or "",
         rolling_summary=rolling_summary or None,
         history_msgs=history,
         user_text=None,
     )
    
    

    # Construir messages compactos para el LLM
    messages_old  = build_messages_for_llm_compact(
        system_preamble=system_preamble or "",
        rolling_summary=rolling_summary or None,
        history_msgs=history,
        user_text=None,   # el helper ya evita duplicar el último HumanMessage
    )

    inspect_messages("antes", messages)
    inspect_messages("despues", messages_old)

    # Añadir el user_text SOLO si es distinto del último HumanMessage
    if user_text and not (history and isinstance(history[-1], HumanMessage) and _norm(history[-1].content) == _norm(user_text)):
        logger.info("AÑADO MENSAJE DE USUARIO")
        messages.append(HumanMessage(content=user_text))
    else:
        logger.info(f"NO AÑADO MENSAJE {user_text} no añadido, history = {history}",extra ={"pretty":True})

    # 2) Actualizar context si hay updates
    if context_updates:
        context.update(context_updates)

    # === Flags derivados usando .get() seguro ===
    addr_ctx = refs_n.get("address_ctx") or {}
    dirs = len(addr_ctx.get("address_list") or [])
    val = ctf._validate_principal()
    if  val.get("needs_update"):
        principal_validation = f.CLIENT_NOT_SELECTED
    else:
        principal_validation =f.CLIENT_NOT_SELECTED

     
    user_ctx_safe = refs_n.get("user_ctx") or {}
    nombre_ok = _filled(user_ctx_safe.get("nombre"))
    apellido_ok = _filled(user_ctx_safe.get("apellido_1"))

    user_flag = "with_user_contact" if (nombre_ok and apellido_ok) else "without_user_contact"
    address_flag = f.ADDR_HAS_ANY if (dirs > 0) else f.ADDR_NOT_ANY
    derived = [user_flag, address_flag] 
    if principal_validation:
        derived.append(principal_validation)
    policy = merge_flags(policy, policy_updates)
    flags = merge_flags(flags, derived, flags_updates)

    # Uso de Timezone para tools
    tz = timezone or (context.get("timezone") if "context" in locals() else None)

    
    
    handler = NodeLogHandler()
    hd2 = PrintToolCb()  # Para debug, imprime los mensajes del grafo

    initial_state = LGState({
        "session_id": session_id,
        "empresa_id": empresa_id,
        "user_id": user_id,
        "canal": canal,
        "lang": lang,
        "context": context,
        "policy": policy,
        "flags": flags,
        "runnable": {"db": db, "logger": logger},
        "messages": messages,  # <- lista de BaseMessage
        "meta": meta or {},
        "memory": memory or {},
        "refs": refs_n or {},  # referencias de estado (p. ej., últimas tool calls),
        "pending_tool_calls": pdt or [],
    })

 

    final_state: LGState = APP_GRAPH.invoke(
        initial_state,
        config={
            "callbacks": [handler, hd2],  # Puedes añadir más callbacks si necesitas
        }
    )

    return final_state
