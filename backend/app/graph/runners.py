# app/graph/runners.py
from __future__ import annotations
from copy import deepcopy
import re
from langchain.callbacks import StdOutCallbackHandler
from langchain.callbacks.base import BaseCallbackHandler
from langchain_core.messages import BaseMessage, SystemMessage, HumanMessage

from typing import Dict, Any, List, Optional
from uuid import UUID
from sqlalchemy.orm import Session

from app.graph.state.state_types import LGState
from app.graph.utils.llm_ctx import get_user_ctx
from app.graph.utils.orders_ctx import build_orders_ctx
from app.graph.utils.access_ctx import build_access_ctx

from app.graph.flags import  merge_flags, VALID_FLAGS as f
from app.graph.make_tools import make_tools
from app.graph.base_graph import APP_GRAPH
from app.graph.state.state_io import from_snapshot_dict
from app.graph.utils.node_logger import NodeLogHandler
from app.graph.utils.history import load_history_from_db, last_n_keep_last_tools, build_messages_for_llm, build_messages_for_llm_compact,inspect_messages,debug_dump_selection
from app.graph.PrintToolCb import PrintToolCb  # Para debug, imprime los mensajes del grafo
from app.services.langfuse import (
    build_langchain_config,
    build_langfuse_metadata,
    create_langfuse_handler,
    get_langfuse_client,
    merge_callbacks,
)
 
from app.crud.session_state import crud_session_state
from app.crud.user import has_valid_contact
from app.core.settings_from_db import SettingsFromDB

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

 

# HELPERS BÁSICOS
def _norm(s: str) -> str:
    return (s or "").strip()


def _filled(v: Any) -> bool:
    if v is None:
        return False
    if isinstance(v, str):
        return v.strip() != ""
    return bool(v)


_EXCLUSIVE_FLAG_GROUPS: List[tuple[str, str]] = [
    (f.USR_HAS_DATA_CONTACT.value, f.USR_WITHOUT_DATA_CONTACT.value),
    (f.ADDR_HAS_ANY.value, f.ADDR_NOT_ANY.value),
    (f.ACCOUNT_SELECTED.value, f.ACCOUNT_NOT_SELECTED.value),
    (f.ADDR_HAS_SELECTED.value, f.ADDR_NOT_SELECTED.value),
    (f.ORDER_SELECTED.value, f.ORDER_NOT_SELECTED.value),
    (f.ORDER_HAS_ANY.value, f.ORDER_NOT_ANY.value),
    (f.ACCESS_SELECTED.value, f.ACCESS_NOT_SELECTED.value),
    (f.ACCESS_HAS_ANY.value, f.ACCESS_NOT_ANY.value),
    (f.QUOTE_ACCEPTED.value, f.WITHOUT_QUOTATION.value),
    (f.WITH_SERVICE_DATE.value, f.WITHOUT_SERVICE_DATE.value),
    (f.PRINCIPAL_VALIDATED.value, f.PRINCIPAL_NOT_VALIDATED.value),
]


def _normalize_exclusive_flags(flags_in: List[str], preferred: Optional[List[str]] = None) -> List[str]:
    """
    Elimina colisiones de flags mutuamente excluyentes.
    Si hay ambos en una pareja, prioriza el valor presente en `preferred`
    (p.ej. los flags derivados del estado real).
    """
    flags = list(dict.fromkeys(flags_in or []))
    preferred_set = set(preferred or [])
    for positive_flag, negative_flag in _EXCLUSIVE_FLAG_GROUPS:
        has_positive = positive_flag in flags
        has_negative = negative_flag in flags
        if not (has_positive and has_negative):
            continue

        if positive_flag in preferred_set and negative_flag not in preferred_set:
            keep = positive_flag
        elif negative_flag in preferred_set and positive_flag not in preferred_set:
            keep = negative_flag
        else:
            keep = negative_flag

        drop = negative_flag if keep == positive_flag else positive_flag
        flags = [fl for fl in flags if fl != drop]

    return flags


# FUNCIÓN PRINCIPAL
def run_turn(
    *,
    db,
    session_id,
    empresa_id,
    canal,
    user_text,
    user_id=None,
    timezone=None,
    system_preamble=None,
    context_updates=None,
    policy_updates=None,
    flags_updates=None,
    first_in_session=True,
    refs_updates=None,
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
    messages_snap, context, policy, flags, meta, refs, memory, pdt,pending_info ,lang= from_snapshot_dict(snap)
    refs_n = deepcopy(refs)

    if first_in_session:
        # No hay mensajes previos, obtener los últimos mensajes de la sesión anteorior, si es del día anterior
        history_all = load_history_from_db(db, session_id) #@ FEATURE_TO_ADD
        history = history_all
        logger.info("STATE_IN:%s",snap,extra={"pretty":True,"topic":"state_in"})
        if (snap or {}).get("memory"):
            snap["memory"] =None
    else:
        history = last_n_keep_last_tools(messages_snap,n=15)
        logger.debug("REDUCCIÓN DE MENSAJES %s",debug_dump_selection(messages_snap, history))
    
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
            "chat_mode": (context_updates or {}).get("chat_mode"),
            "refs":refs
    }

    # Propagar chat_mode (p.ej. modo test/consultor) a todo el grafo
    chat_mode = ctx.get("chat_mode")

    #Obtenemos el contexgto  de usuario y lo cargamos en refs
    user_ctx = get_user_ctx(db,user_id=user_id) or {}
    refs_n.setdefault("user_ctx", {}).update(user_ctx)
    
    adt = ADT.AddressTools(ctx)
    ctf = CTF.CuentaTools(ctx)
    payload_ctf = ctf._list_accounts( ) or []
    payload = adt._list_addresses() or {}
    refs_n["address_ctx"]=payload.get("address_ctx",{})
    account_ctx = payload_ctf.get("account_ctx", {}) or {}
    refs_n["account_ctx"] = account_ctx

    # Asunción operativa: usar cuenta principal (o única cuenta) sin pedir selección explícita.
    selected_ctx = refs_n.get("selected_ctx")
    if not isinstance(selected_ctx, dict):
        selected_ctx = {}

    if not selected_ctx.get("selected_account_id"):
        account_list_raw = account_ctx.get("account_list_raw") or []
        principal_id = None

        for row in account_list_raw:
            if not isinstance(row, dict):
                continue
            if bool(row.get("is_principal")) and row.get("id"):
                principal_id = str(row.get("id"))
                break

        if not principal_id and len(account_list_raw) == 1 and isinstance(account_list_raw[0], dict):
            only_id = account_list_raw[0].get("id")
            if only_id:
                principal_id = str(only_id)

        if principal_id:
            selected_ctx = dict(selected_ctx)
            selected_ctx["selected_account_id"] = principal_id
            refs_n["selected_ctx"] = selected_ctx

    # Inyectar refs externos (p.ej., saludo)
    if refs_updates and isinstance(refs_updates, dict):
        refs_n.update(refs_updates)

    #PENDING ORDERS CTX     

    # órdenes vigentes (no canceladas, no vencidas) con TODAS sus asignaciones futuras
    refs_n.setdefault("orders_ctx", {})
    
    ord = build_orders_ctx(
            db=db,
            empresa_id=str(empresa_id),
            user_id=str(user_id),
        )
    
    logger.info("RUNNER: ORDENES VIVAS %s",ord,extra={"pretty":True})

    refs_n["orders_ctx"]["orders"] = ord
    
    # accesos creados por el usuario 
    refs_n.setdefault("access_ctx", {})
    refs_n.setdefault("accesses_ctx", {})
    acc = build_access_ctx(
        db=db,
        empresa_id=str(empresa_id),
        user_id=str(user_id) if user_id else None,
    )
    refs_n["access_ctx"]["access_list"] = acc
    refs_n["accesses_ctx"]["accesses"] = acc
    rolling_summary = ((snap or {}).get("memory") or {}).get("rolling_summary", "")
    

    # Construir messages que verá el LLM
    messages  = build_messages_for_llm(
         system_prompt=system_preamble or "",
         rolling_summary=rolling_summary or None,
         history_msgs=history,
         user_text=None,
     )
    
    

    # # Construir messages compactos para el LLM
    # messages_old  = build_messages_for_llm_compact(
    #     system_preamble=system_preamble or "",
    #     rolling_summary=rolling_summary or None,
    #     history_msgs=history,
    #     user_text=None,   # el helper ya evita duplicar el último HumanMessage
    # )

    #inspect_messages("antes", messages)
    #inspect_messages("despues", messages_old)

    # Añadir el user_text SOLO si es distinto del último HumanMessage
    if user_text and not (history and isinstance(history[-1], HumanMessage) and _norm(history[-1].content) == _norm(user_text)):
         messages.append(HumanMessage(content=user_text))
    
    # 2) Actualizar context si hay updates
    if context_updates:
        context.update(context_updates)
        if "chat_mode" in context_updates:
            val = context_updates.get("chat_mode")
            if val is None:
                context.pop("chat_mode", None)
                ctx.pop("chat_mode", None)
            else:
                ctx["chat_mode"] = val

    # === Flags derivados usando .get() seguro ===
    flags_ctx = ctx.get("flags") or [] 
    addr_ctx = refs_n.get("address_ctx") or {}
    dirs = len(addr_ctx.get("address_list") or [])
    sel_ctx = refs_n.get("selected_ctx") or {}
    # --- Validación de principal (facturación) ---
    account_selx = f.ACCOUNT_SELECTED.value if sel_ctx.get("selected_account_id") else f.ACCOUNT_NOT_SELECTED.value
    addr_sel = f.ADDR_HAS_SELECTED.value if sel_ctx.get("selected_address_id") else f.ADDR_NOT_SELECTED.value
    order_sel = f.ORDER_SELECTED.value if sel_ctx.get("selected_order_id") else f.ORDER_NOT_SELECTED.value
    orders_flag = f.ORDER_HAS_ANY.value if ord else f.ORDER_NOT_ANY.value
    access_sel = f.ACCESS_SELECTED.value if sel_ctx.get("selected_access_id") else f.ACCESS_NOT_SELECTED.value
    accesses_flag = f.ACCESS_HAS_ANY.value if acc else f.ACCESS_NOT_ANY.value
    date_flag = f.WITHOUT_SERVICE_DATE.value if f.WITH_SERVICE_DATE.value not in flags else f.WITH_SERVICE_DATE.value
    #val = ctf._validate_principal()
    #if  val.get("needs_update"):
    #    principal_validation = f.PRINCIPAL_NOT_VALIDATED
    #else:
    #    principal_validation =f.PRINCIPAL_VALIDATED

     
    user_ctx_safe = refs_n.get("user_ctx") or {}
    nombre_ok = _filled(user_ctx_safe.get("nombre"))
    apellido_ok = _filled(user_ctx_safe.get("apellido_1"))
    email_ok = _filled(user_ctx_safe.get("email"))
    telefono_contacto_ok  = _filled(user_ctx_safe.get("telefono_contacto"))
    contact_ok = nombre_ok and apellido_ok and (email_ok and telefono_contacto_ok)

    user_flag = f.USR_HAS_DATA_CONTACT.value     if (contact_ok) else f.USR_WITHOUT_DATA_CONTACT.value
    address_flag = f.ADDR_HAS_ANY.value if (dirs > 0) else f.ADDR_NOT_ANY.value
    # Flag de cotización confirmada; corregido typo del enum
    quotation_flag = f.QUOTE_ACCEPTED.value if (f.QUOTE_ACCEPTED.value in flags_ctx) else f.WITHOUT_QUOTATION.value
    derived = [user_flag, address_flag, account_selx, addr_sel, order_sel, orders_flag, access_sel, accesses_flag, quotation_flag, date_flag]   #if principal_validation:
    #    derived.append(principal_validation)
    policy = merge_flags(policy, policy_updates)
    flags = merge_flags(flags, derived, flags_updates)
    flags = _normalize_exclusive_flags(flags, preferred=derived)

    runtime_message = ""
    try:
        function_codes = SettingsFromDB.get_empresa_function_codes(db, empresa_id)
        autoregistro_enabled = "autoregistro" in function_codes
    except Exception:
        autoregistro_enabled = True
        logger.exception("RUNNER: error leyendo funciones de empresa")

    if not autoregistro_enabled and dirs == 0:
        runtime_message = (
            "Autoregistro deshabilitado: el cliente no tiene direccion registrada. "
            "Informa que no puede solicitar servicios por este canal y debe contactar con un "
            "administrador para registrar su cuenta/direccion."
        )
    refs_n["runtime_message"] = runtime_message

    # Uso de Timezone para tools
    tz = timezone or (context.get("timezone") if "context" in locals() else None)

    
    
    handler = NodeLogHandler()
    hd2 = PrintToolCb()  # Para debug, imprime los mensajes del grafo
    langfuse_handler = create_langfuse_handler()
    root_callbacks = merge_callbacks([handler, hd2, langfuse_handler])
    trace_metadata = build_langfuse_metadata(
        session_id=str(session_id),
        user_id=str(user_id) if user_id else None,
        tags=["langgraph", "run_turn", f"canal_{canal}"],
        metadata={
            "empresa_id": str(empresa_id) if empresa_id else None,
            "canal": canal,
            "chat_mode": ctx.get("chat_mode"),
        },
    )
    invoke_config = build_langchain_config(
        callbacks=root_callbacks,
        metadata=trace_metadata,
    )

    initial_state = LGState({
        "session_id": session_id,
        "empresa_id": empresa_id,
        "user_id": user_id,
        "canal": canal,
        "lang": lang,
        "context": context,
        "policy": policy,
        "flags": flags,
        "runnable": {
            "db": db,
            "logger": logger,
            "session_id": session_id,
            "empresa_id": empresa_id,
            "user_id": user_id,
            "callbacks": root_callbacks,
            "trace_metadata": trace_metadata,
        },
        "messages": messages,  # <- lista de BaseMessage
        "meta": meta or {},
        "memory": memory or {},
        "refs": refs_n or {},  # referencias de estado (p. ej., últimas tool calls),
        "pending_tool_calls": pdt or [],
        "pending_info": pending_info or {}
    })

 

    final_state: LGState = APP_GRAPH.invoke(
        initial_state,
        config=invoke_config,
    )

    langfuse_client = get_langfuse_client()
    if langfuse_client is not None:
        try:
            langfuse_client.flush()
        except Exception:
            logger.exception("RUNNER: error haciendo flush de Langfuse")

    return final_state
