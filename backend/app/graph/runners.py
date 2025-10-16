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
from app.graph.flags import derive_flags_from_db, merge_flags, VALID_FLAGS as f
from app.graph.make_tools import make_tools
from app.graph.base_graph import APP_GRAPH
from app.graph.state_io import from_snapshot_dict
from app.graph.utils.node_logger import NodeLogHandler
from app.graph.utils.history import load_history_from_db, last_n, build_messages_for_llm
from app.graph.PrintToolCb import PrintToolCb  # Para debug, imprime los mensajes del grafo

from app.crud.session_state import crud_session_state
from app.crud.user import has_valid_contact

# Reutilizamos tools para obtener primer estado
import app.graph.tools_pkg.direcciones_tool as ADT
import app.graph.tools_pkg.cuentas_facturacion as CTF

# Control de log
import logging
log = logging.getLogger("app.graph")
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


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

    # ❶ Construir ctx ANTES del if, usando policy/flags del snapshot (serán mergeados luego)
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

    # ❷ Instanciar helpers/tools ANTES del if (para poder usarlos siempre)
    adt = ADT.AddressTools(ctx)
    ctf = CTF.ClienteTools(ctx)

    if first_in_session:
        # No hay mensajes previos, obtener los últimos mensajes de la sesión anterior (si es del día anterior)
        history_all = load_history_from_db(db, session_id)  # @ FEATURE_TO_ADD
        history = last_n(history_all, n=16)

        # Obtener el contexto de usuario y cargar en refs
        user_ctx = get_user_ctx(db, user_id=user_id) or {}
        refs_n.setdefault("user_ctx", {}).update(user_ctx)

        # Precargar vistas: clientes y direcciones
        payload_ctf = ctf._list_clients() or {}
        log.info("PAYLOAD CTF:%s", payload_ctf)

        payload_addr = adt._list_addresses() or {}
        refs_n["address_ctx"] = payload_addr.get("address_ctx", {})
        refs_n["user_ctx"] = user_ctx
        refs_n["client_ctx"] = payload_ctf.get("client_ctx", {})

    else:
        history = last_n(messages_snap, n=15)

    rolling_summary = ((snap or {}).get("memory") or {}).get("rolling_summary", "")

    # Construir messages que verá el LLM
    messages = build_messages_for_llm(
        system_prompt=system_preamble or "",
        rolling_summary=rolling_summary or None,
        history_msgs=history,
        user_text=None,
    )
    # Añadir el user_text SOLO si es distinto del último HumanMessage
    if user_text and not (history and isinstance(history[-1], HumanMessage) and _norm(history[-1].content) == _norm(user_text)):
        messages.append(HumanMessage(content=user_text))

    # 2) Actualizar context si hay updates
    if context_updates:
        context.update(context_updates)

    # === Flags derivados usando .get() seguro ===
    addr_ctx = refs_n.get("address_ctx") or {}
    dirs = len(addr_ctx.get("address_list") or [])

    # ❸ Llamada robusta a validate principal (solo log informativo)
    try:
        val = ctf._validate_principal()
    except Exception as e:
        val = None
        logger.debug("validate_principal no disponible: %s", e)
    print(f"validate PRINCIPAL:{val}")

    user_ctx_safe = refs_n.get("user_ctx") or {}
    nombre_ok = _filled(user_ctx_safe.get("nombre"))
    apellido_ok = _filled(user_ctx_safe.get("apellido_1"))

    user_flag = "with_user_contact" if (nombre_ok and apellido_ok) else "without_user_contact"
    address_flag = f.ADDR_HAS_ANY if (dirs > 0) else f.ADDR_NOT_ANY
    derived = [user_flag, address_flag]

    policy = merge_flags(policy, policy_updates)
    flags = merge_flags(flags, derived, flags_updates)

    # Uso de Timezone para tools
    tz = timezone or (context.get("timezone") if "context" in locals() else None)

    print(f"Policy: {policy}, Flags: {flags}, Timezone: {tz}")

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

    print(f'Ejecutando turno {session_id} ({canal}): {len(messages)} mensajes, context={context}, policy={policy}, flags={initial_state["flags"]}')
    # print("[RUN] LLM window len:", len(messages))
    # print("[RUN] First:", type(messages[0]).__name__)
    # print("[RUN] Last:", type(messages[-1]).__name__)

    final_state: LGState = APP_GRAPH.invoke(
        initial_state,
        config={
            "callbacks": [handler, hd2],  # Puedes añadir más callbacks si necesitas
        }
    )

    return final_state
