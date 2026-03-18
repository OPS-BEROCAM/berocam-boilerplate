# app/graph/post_tools_handlers.py
from __future__ import annotations
from app.utils.logger import logger
from typing import Any, Dict, List, Callable
import copy
from datetime import datetime

from app.graph.flags import VALID_FLAGS as f
from app.graph.flags import add_flag, del_flag
from app.graph.state.pending_info_helpers import clear_pending_info_delta 
from app.graph.utils.confirm_flow import ( 
    get_pending, set_pending_collecting_delta, 
)
from app.pricing_ast_v2.crear_cotizacion_tool import CrearCotizacionResponse
from datetime import timedelta



def _add_flag(flags: List[str], flag: str) -> None:
    if flag and flag not in flags:
        flags.append(flag)


def _remove_flag(flags: List[str], flag: str) -> None:
    if not flags:
        return
    flags[:] = [f for f in flags if f != flag]


def _set_ref(refs: Dict[str, Any], key: str, value: Any) -> None:
    if value is not None:
        refs[key] = value

def _clear_selected_ctx(refs: Dict[str, Any], existing_refs: Dict[str, Any]) -> None:
    """
    Borra el bloque selected_ctx (limpia selecciones previas de dirección/cuenta/orden)
    copiándolo como {} si existía en refs previos.
    """
    if "selected_ctx" in existing_refs or "selected_ctx" in refs:
        refs["selected_ctx"] = {}


def clear_context(flags: List[str]) -> tuple[List[str], List[str], Dict[str, Any]]:
    """
    Limpia el contexto de selección tras crear una orden.

    Devuelve:
      - flags_before: copia de entrada.
      - flags_after: flags tras limpiar selecciones y estados de orden/cotización.
      - refs_delta: refs a aplicar (selected_ctx vacía y main_flow en blanco).
    """
    flags_before = list(flags or [])
    flags_after = list(flags or [])
    had_with_orders = f.ORDER_HAS_ANY.value in flags_after
    had_without_orders = f.ORDER_NOT_ANY.value in flags_after

    _remove_flag(flags_after, "pending_confirmation")
    _remove_flag(flags_after, "awaiting_user_input")
    _remove_flag(flags_after, f.NEEDS_CONFIRMATION.value)
    _add_flag(flags_after, f.ACCOUNT_NOT_SELECTED.value)
    _add_flag(flags_after, f.ADDR_NOT_SELECTED.value)
    _remove_flag(flags_after, f.ACCOUNT_SELECTED.value)
    _remove_flag(flags_after, f.ADDR_HAS_SELECTED.value)
    # No forzar disponibilidad de órdenes aquí: se conserva el estado previo.
    _remove_flag(flags_after, f.ORDER_HAS_ANY.value)
    _remove_flag(flags_after, f.ORDER_NOT_ANY.value)
    if had_without_orders:
        _add_flag(flags_after, f.ORDER_NOT_ANY.value)
    elif had_with_orders:
        _add_flag(flags_after, f.ORDER_HAS_ANY.value)
    _remove_flag(flags_after, f.ORDER_SELECTED.value)
    _add_flag(flags_after, f.ORDER_NOT_SELECTED.value)
    _remove_flag(flags_after, f.QUOTE_ACCEPTED.value)
    _add_flag(flags_after, f.WITHOUT_QUOTATION.value)
    _add_flag(flags_after, f.WITHOUT_SERVICE_DATE.value)
    _remove_flag(flags_after, f.WITH_SERVICE_DATE.value)

    refs_delta = {
        "__refs_ops__": {"delete": [["selected_ctx"]]},
        "__task_reset__": True,
    }
    return flags_before, flags_after, refs_delta


def _cleanup_after_write_if_ok(tool_name: str, payload: Dict[str, Any], flags: List[str], refs: Dict[str, Any]) -> None:
    """
    Tras ejecutar una WRITE confirmada y exitosa (status='ok'),
    limpia pending_info y flags de confirmación. No añade argumentos.
    """
    if (payload or {}).get("status") != "ok":
        return
    state_view = {"refs": refs, "flags": flags}
    p = get_pending(state_view)
    if not p:
        return
    if p.get("stage") == "confirm_asked" and p.get("tool") == tool_name:
        del_flag(state_view, "confirmed")
        del_flag(state_view, f.NEEDS_CONFIRMATION.value)
        del_flag(state_view, "needs_params")
        del_flag(state_view,f.ADDR_HAS_SELECTED.value)
        del_flag(state_view,f.ACCOUNT_SELECTED.value)
       


def _ret(flags: List[str], refs: Dict[str, Any]) -> Dict[str, Any]:
    """Estandariza la respuesta del handler."""
    ret = {}
    if flags:
        ret["flags"] = list(flags)
    if refs:
        ret["refs"] = dict(refs)

    return ret

def _after_status(flags: List[str], refs: Dict[str, Any], status: str) -> None:
    """
    Efectos comunes tras cada tool:
      - Guarda last_tool_status en refs.
      - Marca/limpia awaiting_user_input según estado.
    """
    s = (status or "").lower()
    refs["last_tool_status"] = s
    if s in {"need_more_data", "require_fields", "error"}:
        _add_flag(flags, "awaiting_user_input")
    else:
        _remove_flag(flags, "awaiting_user_input")

# ================== Flags (tool de workflow) ==================

def on_actualizar_flags(payload: Dict[str, Any], flags: List[str], refs: Dict[str, Any]) -> Dict[str, Any]:
    """Aplica cambios de flags emitidos por actualizar_flags_tool.

    Espera payload:
      {
        "status": "ok",
        "kind": "flags_update",
        "set": ["a", ...],
        "removed": ["b", ...]
      }
    """
    status = (payload.get("status") or "").lower()
    if status != "ok":
        return {}

    flags_n = list(flags or [])
    for fl in payload.get("removed") or []:
        if isinstance(fl, str) and fl in flags_n:
            flags_n.remove(fl)
    for fl in payload.get("set") or []:
        if isinstance(fl, str) and fl not in flags_n:
            flags_n.append(fl)

    return _ret(flags_n, {})

# ================== Refs ==================

def on_actualizar_refs(payload: Dict[str, Any], flags: List[str], refs: Dict[str, Any]) -> Dict[str, Any]:
    """Aplica cambios de refs emitidos por actualizar_refs_tool.

    Espera payload:
      {
        "status": "ok",
        "kind": "refs_update",
        "set": [{"key": "x", "value": ...}, ...]
      }
    """
    status = (payload.get("status") or "").lower()
    if status != "ok":
        return {}

    refs_n: Dict[str, Any] = {}
    items = payload.get("set") or payload.get("changes") or []
    for item in items:
        if not isinstance(item, dict):
            continue
        key = item.get("key")
        if isinstance(key, str) and key.strip():
            refs_n[key.strip()] = item.get("value")
            continue
        # Soporte a formato {"mi_ref": "valor"} en listas
        if len(item) == 1:
            k, v = next(iter(item.items()))
            if isinstance(k, str) and k.strip():
                refs_n[k.strip()] = v

    return _ret(list(flags or []), refs_n)

# ================== Handlers por tool ==================

def on_update_user(payload: Dict[str, Any], flags: List[str], refs: Dict[str, Any]) -> Dict[str, Any]:
    
    status = (payload.get("status") or "").lower()
    flags_n = list(flags)
    #refs_n = copy.deepcopy(refs)
    refs_n : Dict[str, Any] = {} 
   
    if status != "already_current":

        if status == "ok":
            _add_flag(flags_n, f.USR_HAS_DATA_CONTACT.value)
            _remove_flag(flags_n, f.USR_WITHOUT_DATA_CONTACT.value)
            if cid := payload.get("contact_id"):
                refs_n["contact_id"] = cid

            # Campos actualizados y vista user_ctx (si llega)
            #refs_n["user_updated_fields"] = payload.get("updated_fields", [])
            add_ctx = payload.get("user_ctx", {})
            refs_n["user_ctx"] = add_ctx
            

        elif status == "error":
            logger.error("on_update_user error payload:%s",payload,extra={"pretty":True})
            
     
    return _ret(flags_n, refs_n)


def on_crear_fechahora(payload: Dict[str, Any], flags: List[str], refs: Dict[str, Any]) -> Dict[str, Any]:
    """Marca fecha/hora de servicio como disponible tras crear_fechahora_tool."""
    status = (payload.get("status") or "").lower()
    if status != "ok":
        return {}

    flags_n = list(flags or [])
    _add_flag(flags_n, f.WITH_SERVICE_DATE.value)
    _remove_flag(flags_n, f.WITHOUT_SERVICE_DATE.value)
    return _ret(flags_n, {})


def on_cancelar_procedimiento(payload: Dict[str, Any], flags: List[str], refs: Dict[str, Any]) -> Dict[str, Any]:
    """Cancela el procedimiento actual y limpia contexto de selección."""
    status = (payload.get("status") or "").lower()
    if status != "ok":
        return {}

    _, flags_after, refs_delta = clear_context(flags)
    # Limpieza defensiva: evita coexistencia de flags selected y not_selected
    flags_after = [
        fl for fl in (flags_after or [])
        if fl not in {
            f.ADDR_HAS_SELECTED.value,
            f.ACCOUNT_SELECTED.value,
            f.ORDER_SELECTED.value,
        }
    ]
    for fl in (
        f.ADDR_NOT_SELECTED.value,
        f.ACCOUNT_NOT_SELECTED.value,
        f.ORDER_NOT_SELECTED.value,
    ):
        if fl not in flags_after:
            flags_after.append(fl)

    refs_n = dict(refs_delta or {})
    refs_n["main_flow"] = "determinar:procedimiento"
    refs_n["main_flow_candidate"] = "determinar:procedimiento"
    refs_n["__refs_ops__"] = {"delete": [["selected_ctx"]]}
    return _ret(flags_after, refs_n)


def on_address_list(payload: Dict[str, Any], flags: List[str], refs: Dict[str, Any]) -> Dict[str, Any]:
    """
    Espera: {"status":"ok","kind":"address_ctx","address_ctx":{"address_list":[...], ...}}
    """
    flags_n = list(flags)
    #refs_n = copy.deepcopy(refs)
    refs_n : Dict[str, Any] = {}
    
    status = payload.get("status")
    
    if status != "already_current":
        if status == "ok":
            add_ctx = payload.get("address_ctx", {}) or {}
            items = (add_ctx.get("address_list") or []) if isinstance(add_ctx, dict) else []
            refs_n["address_ctx"] = add_ctx

            if items:
                _add_flag(flags_n, f.ADDR_HAS_ANY.value)
                _remove_flag(flags_n, f.ADDR_NOT_ANY.value)
            else:
                _add_flag(flags_n, f.ADDR_NOT_ANY.value)
                _remove_flag(flags_n, f.ADDR_HAS_ANY.value)
            

        elif status == "error":
            logger.error("on_address_list error payload:%s",payload,extra={"pretty":True})
    
    return _ret(flags_n, refs_n)

def on_listar_cuotas(payload: Dict[str, Any], flags: List[str], refs: Dict[str, Any]) -> Dict[str, Any]:
    """
    Handler mínimo para listar_cuotas_tool.
    Mantiene el estado intacto y evita caer en la rama de "sin handler específico".
    """
    status = (payload.get("status") or "").lower()
    if status == "error":
        logger.error("on_listar_cuotas error payload:%s", payload, extra={"pretty": True})
    return _ret(list(flags or []), {})

def on_address_select(payload: Dict[str, Any], flags: List[str], refs: Dict[str, Any]) -> Dict[str, Any]:
    """
    Espera: {"status":"ok","kind":"address_select","address_ctx":{...}}
    """
    flags_n = list(flags)
    #refs_n = copy.deepcopy(refs)
    refs_n : Dict[str, Any] = {}
     

    status = payload.get("status") 
    #Recibe selected_address de selected_ctx
    add_ctx = payload.get("selected_ctx", {}) 
    logger.info("status:%s,selected_ctx:%s-payload:%s",status,add_ctx,payload,extra={"pretty":True})

    if status in {"ok", "already_current"}:
        merged_ctx = dict((refs or {}).get("selected_ctx", {}) or {})
        direccion_id = ((payload or {}).get("args_norm") or {}).get("direccion_id")
        if isinstance(add_ctx, dict) and add_ctx:
            merged_ctx.update(add_ctx)
        if direccion_id:
            merged_ctx["selected_address_id"] = direccion_id
        if merged_ctx:
            refs_n["selected_ctx"] = merged_ctx
        _add_flag(flags_n, f.ADDR_HAS_SELECTED.value)
        _remove_flag(flags_n, f.ADDR_NOT_SELECTED.value)
    elif status == "error":
        logger.error("on_address_select error payload:%s",payload,extra={"pretty":True})


    return _ret(flags_n, refs_n)


def on_address_create(payload: Dict[str, Any], flags: List[str], refs: Dict[str, Any]) -> Dict[str, Any]:
    """
    Espera: {"status":"ok","kind":"address_create","address_ctx":{...}}
    """
    flags_n = list(flags)
    #refs_n = copy.deepcopy(refs)
    refs_n : Dict[str, Any] = {}

    add_ctx = payload.get("selected_ctx", {}) or {}

    status = payload.get("status")
    if status == "ok":
        refs_n["selected_ctx"] = add_ctx
        _add_flag(flags_n, f.ADDR_HAS_SELECTED.value)
        _add_flag(flags_n, f.ADDR_HAS_ANY.value)
        _remove_flag(flags_n, f.ADDR_NOT_SELECTED.value)
        _remove_flag(flags_n, f.ADDR_NOT_ANY.value)
        
    elif status == "error":
        logger.error("on_address_create error payload:%s",payload,extra={"pretty":True})
       
    return _ret(flags_n, refs_n)


def on_address_update(payload: Dict[str, Any], flags: List[str], refs: Dict[str, Any]) -> Dict[str, Any]:
    """
    Espera: {"status":"ok","kind":"address_update","address_ctx":{...}}
    """
    flags_n = list(flags)
    #refs_n = copy.deepcopy(refs)
    refs_n : Dict[str, Any] = {}

    add_ctx = payload.get("selected_ctx", {}) or {}
    status = payload.get("status")
    if status != "already_current":
        if status == "ok":
            refs_n["selected_ctx"] = add_ctx
            _add_flag(flags_n, f.ADDR_HAS_SELECTED.value)
            _add_flag(flags_n, f.ADDR_HAS_ANY.value)
            _remove_flag(flags_n, f.ADDR_NOT_SELECTED.value)
            _remove_flag(flags_n, f.ADDR_NOT_ANY.value)
             
        elif status == "error":
            logger.error("on_address_update error payload:%s",payload,extra={"pretty":True})
       
    return _ret(flags_n, refs_n)




def on_select_account(payload: Dict[str, Any], flags: List[str], refs: Dict[str, Any]) -> Dict[str, Any]:
    """
    Espera: {"status":"ok","kind":"account_select","account_ctx":{...}}
    Activa únicamente account_selected (selección explícita/alta).
    """
    flags_n = list(flags)
    #refs_n = copy.deepcopy(refs)
    refs_n : Dict[str, Any] = {}
    
    
    status = payload.get("status")
    add_ctx = payload.get("selected_ctx", {}) or {}
    
    if status != "already_current":
        if status == "ok":
            refs_n["selected_ctx"] = add_ctx
            _add_flag(flags_n, f.ACCOUNT_SELECTED.value)
            _remove_flag(flags_n, f.ACCOUNT_NOT_SELECTED.value)
        elif status == "error":
            logger.error("on_select_account error payload:%s",payload,extra={"pretty":True})
            
    return _ret(flags_n, refs_n)


def on_update_account(payload: Dict[str, Any], flags: List[str], refs: Dict[str, Any]) -> Dict[str, Any]:
    """
    Espera: {"status":"ok","kind":"account_update","account_ctx":{...},"is_principal":bool?}
    Activa únicamente account_selected tras update correcto.
    """
    flags_n = list(flags)
    #refs_n = copy.deepcopy(refs)
    refs_n : Dict[str, Any] = {}    
    
    status = payload.get("status")
    add_ctx = payload.get("selected_ctx", {}) or {}
   

    if status != "already_current":
        if status == "ok":
            refs_n["selected_ctx"] = add_ctx
            _add_flag(flags_n, f.ACCOUNT_SELECTED.value)
            _remove_flag(flags_n, f.ACCOUNT_NOT_SELECTED.value)
            
        elif status == "error":
            logger.error("on_update_account error payload:%s",payload,extra={"pretty":True})
    
    return _ret(flags_n, refs_n)

# ===== Handlers de órdenes (sin inyección de argumentos) =====

def on_create_orden(payload: Dict[str, Any], flags: List[str], refs: Dict[str, Any]) -> Dict[str, Any]:
    """
    Handler opcional para una tool de creación de orden.
    Solo refleja el payload en flags/refs. No sintetiza ni añade args.
    """
    status = (payload.get("status") or "").lower()
    flags_n = list(flags)
    #refs_n = copy.deepcopy(refs)
    refs_n : Dict[str, Any] = {}    
    
    if status in {"require_confirmation", "pending_confirmation"}: # confirmación pendiente, no debería pasar por aquí
        _add_flag(flags_n, "pending_confirmation")
        _add_flag(flags_n, "awaiting_user_input")
        prev = payload.get("preview") or {}
        #_set_ref(refs_n, "preview_create_orden", prev)
        #_set_ref(refs_n, "ask_create_orden_message", payload.get("message"))
        logger.warning("on_create_orden received unexpected pending_confirmation status in payload:%s",payload,extra={"pretty":True})

    elif status == "need_more_data":
        _add_flag(flags_n, "awaiting_user_input")
        #_set_ref(refs_n, "missing_create_orden", payload.get("missing"))
        #_set_ref(refs_n, "ask_create_orden_message", payload.get("message"))

    elif status in {"ok", "already_current"}:
        has_ids = payload.get("orden_id") and payload.get("cuenta_id") and payload.get("direccion_id")
        if has_ids:
            _, flags_n, reset_refs = clear_context(flags_n)
            _add_flag(flags_n, f.ORDER_HAS_ANY.value)
            _remove_flag(flags_n, f.ORDER_NOT_ANY.value)
            refs_n.update(reset_refs)
                      
        #    _set_ref(refs_n, "cuenta_id", payload.get("cuenta_id"))
        #    _set_ref(refs_n, "direccion_id", payload.get("direccion_id"))
        #    _set_ref(refs_n, "orden_id", payload.get("orden_id"))
        #    _set_ref(refs_n, "contacto_id", payload.get("contacto_id"))

        #    if payload.get("echo"):
        #        refs_n["create_orden_echo"] = payload["echo"]

        elif status == 'error':
            logger.error("on_create_orden error payload:%s",payload,extra={"pretty":True})

    
        
        

    #_after_status(flags_n, refs_n, status)
        
    return _ret( flags_n, refs_n)


def on_update_orden(payload: Dict[str, Any], flags: List[str], refs: Dict[str, Any]) -> Dict[str, Any]:
    """
    Handler para actualizar_orden_tool.
    No limpia el contexto; refresca la orden en orders_ctx/selected_ctx.
    """
    if not isinstance(payload, dict):
        return _ret(flags, refs)

    status = (payload.get("status") or "").lower()
    if status not in {"ok", "already_current"}:
        return _ret(flags, refs)

    orden_id = payload.get("orden_id")
    if not orden_id:
        return _ret(flags, refs)

    flags_n = list(flags or [])
    refs_n: Dict[str, Any] = dict(refs or {})

    orden_ctx = payload.get("orden_ctx") or {}

    # --- selected_ctx ---
    sel_ctx = dict(refs_n.get("selected_ctx") or {})
    sel_ctx["selected_order_id"] = orden_id
    refs_n["selected_ctx"] = sel_ctx

    # --- orders_ctx.orders ---
    orders_ctx = dict(refs_n.get("orders_ctx") or {})
    orders = list(orders_ctx.get("orders") or [])

    def _merge_order(o: Dict[str, Any]) -> Dict[str, Any]:
        o = dict(o or {})
        if orden_ctx:
            for k in ("cuenta_id", "direccion_id", "zona_id", "observaciones"):
                if orden_ctx.get(k) is not None:
                    o[k] = orden_ctx.get(k)
            asign = orden_ctx.get("asignacion") or {}
            inner = dict(o.get("orden") or {})
            if asign.get("fecha"):
                inner["fecha"] = asign["fecha"]
            if asign.get("hora_inicio"):
                inner["hora_inicio"] = asign["hora_inicio"]
            if asign.get("zona_id"):
                inner["zona"] = asign["zona_id"]
            if orden_ctx.get("observaciones") is not None:
                inner["observaciones"] = orden_ctx.get("observaciones")
            o["orden"] = inner

            # Actualiza proxima_programada_utc coherente con nueva fecha/hora.
            try:
                fecha_s = inner.get("fecha")
                hora_s = inner.get("hora_inicio")
                if fecha_s and hora_s:
                    existing = o.get("proxima_programada_utc")
                    offset = None
                    if isinstance(existing, str):
                        try:
                            existing_dt = datetime.fromisoformat(existing)
                            offset = existing_dt.utcoffset()
                        except Exception:
                            offset = None

                    dt_local = datetime.fromisoformat(f"{fecha_s}T{hora_s}")
                    if offset:
                        dt_utc = dt_local - offset
                        o["proxima_programada_utc"] = dt_utc.isoformat()
                    else:
                        # fallback: guardar sin zona, al menos con la fecha/hora nueva
                        o["proxima_programada_utc"] = f"{fecha_s}T{hora_s}"
            except Exception:
                pass
        return o

    updated = False
    for idx, ord_item in enumerate(orders):
        if str(ord_item.get("orden_id")) == str(orden_id):
            orders[idx] = _merge_order(ord_item)
            updated = True
            break
    if not updated:
        orders.append(_merge_order({"orden_id": orden_id}))

    orders_ctx["orders"] = orders
    refs_n["orders_ctx"] = orders_ctx

    _add_flag(flags_n, f.ORDER_HAS_ANY.value)
    _remove_flag(flags_n, f.ORDER_NOT_ANY.value)
    _add_flag(flags_n, f.ORDER_SELECTED.value)
    _remove_flag(flags_n, f.ORDER_NOT_SELECTED.value)

    return _ret(flags_n, refs_n)


def on_crear_acceso(payload: Dict[str, Any], flags: List[str], refs: Dict[str, Any]) -> Dict[str, Any]:
    """
    Handler para crear_acceso_tool.
    Limpia el contexto tras un acceso creado correctamente.
    """
    status = (payload.get("status") or "ok").lower()
    if status not in {"ok", "already_current"}:
        return {}

    _, flags_n, reset_refs = clear_context(flags)
    refs_n: Dict[str, Any] = {}
    refs_n.update(reset_refs)
    return _ret(flags_n, refs_n)


def on_crear_cotizacion(payload: Dict[str, Any], flags: List[str], refs: Dict[str, Any]) -> Dict[str, Any]:
    """
    Handler para crear_cotizacion_tool.

    - Si status == 'ok', guarda la cotización en:
        refs.last_quotation        -> objeto compatible con CotizacionIn
        refs.last_quotation_ts     -> timestamp ISO
        refs.selected_ctx.selected_quotation -> mismo objeto (por comodidad)
        y activa un flag 'quotation_available'.

    - En otros estados, no modifica flags/refs.
    """
    if not isinstance(payload, dict):
        return _ret(flags, refs)

    status = (payload.get("status") or "ok").lower()
    if status != "ok" and status != 'confirm':
        return _ret(flags, refs)

    try:
        cot_resp = CrearCotizacionResponse.model_validate(payload)
    except Exception:
        # Si no encaja con el schema, no tocamos nada
        return _ret(flags, refs)

    quotation = cot_resp.cotizacion.model_dump()
    try:
        # Asegura que selected_quotation queda siempre con el shape exacto de CotizacionOut
        quotation = cot_resp.cotizacion.__class__.model_validate(quotation).model_dump()
    except Exception:
        pass

    flags_n = list(flags)
    refs_n: Dict[str, Any] = dict(refs or {})

    # 1) Última cotización plana
    refs_n["last_quotation"] = quotation
    refs_n["last_quotation_ts"] = datetime.utcnow().isoformat()

    # 2) También en selected_ctx
    sel_ctx = dict(refs_n.get("selected_ctx") or {})
    sel_ctx["selected_quotation"] = quotation
    refs_n["selected_ctx"] = sel_ctx

    

    return _ret(flags_n, refs_n)


def on_orden_select(payload: Dict[str, Any], flags: List[str], refs: Dict[str, Any]) -> Dict[str, Any]:
    """
    Handler opcional para una tool de creación de orden.
    Solo refleja el payload en flags/refs. No sintetiza ni añade args.
    """
    status = (payload.get("status") or "").lower()
    flags_n = list(flags or [])
    refs_n: Dict[str, Any] = dict(refs or {})

    def _find_order(order_id: str) -> Dict[str, Any]:
        """
        Busca la orden seleccionada en las vistas conocidas (order_ctx/order_list u orders_ctx/orders).
        Devuelve el dict de la orden o {} si no se encuentra.
        """
        if not order_id:
            return {}

        candidates: List[Dict[str, Any]] = []
        for ctx_key, list_key in (("order_ctx", "order_list"), ("orders_ctx", "orders")):
            ctx = refs_n.get(ctx_key) or {}
            if isinstance(ctx, dict) and isinstance(ctx.get(list_key), list):
                candidates.extend([i for i in ctx[list_key] if isinstance(i, dict)])

        for item in candidates:
            for k in ("order_id", "orden_id", "id", "id_orden"):
                if str(item.get(k) or "") == str(order_id):
                    return item
        return {}

    if status != "already_current":
        if status == "ok":
            _add_flag(flags_n, f.ORDER_SELECTED.value)
            _remove_flag(flags_n, f.ORDER_NOT_SELECTED.value)

            # Mantén ctx previo y complementa con lo devuelto por la tool.
            sel_ctx = dict(refs_n.get("selected_ctx") or {})
            sel_ctx.update(payload.get("selected_ctx") or {})
            refs_n["selected_ctx"] = sel_ctx

            selected_order_id = sel_ctx.get("selected_order_id")
            order_info = _find_order(selected_order_id)

            # Propaga cuenta/dirección si están disponibles en la orden.
            if order_info:
                acct_id = order_info.get("cuenta_id")
                addr_id = order_info.get("direccion_id")
                if acct_id:
                    sel_ctx["selected_account_id"] = str(acct_id)
                    _add_flag(flags_n, f.ACCOUNT_SELECTED.value)
                    _remove_flag(flags_n, f.ACCOUNT_NOT_SELECTED.value)
                if addr_id:
                    sel_ctx["selected_address_id"] = str(addr_id)
                    _add_flag(flags_n, f.ADDR_HAS_SELECTED.value)
                    _remove_flag(flags_n, f.ADDR_NOT_SELECTED.value)

                quotation = order_info.get("cotizacion") or order_info.get("quotation")
                if quotation:
                    sel_ctx["selected_quotation"] = quotation
                    refs_n["last_quotation"] = quotation
                    refs_n["last_quotation_ts"] = datetime.utcnow().isoformat()

            refs_n["selected_ctx"] = sel_ctx

            # Si hay lista de órdenes en el contexto, mantenemos ORDER_HAS_ANY.
            order_list = (refs_n.get("order_ctx") or {}).get("order_list") or (refs_n.get("orders_ctx") or {}).get("orders")
            if order_list:
                _add_flag(flags_n, f.ORDER_HAS_ANY.value)
                _remove_flag(flags_n, f.ORDER_NOT_ANY.value)
        else:
            order_list = (refs_n.get("order_ctx") or {}).get("order_list") or (refs_n.get("orders_ctx") or {}).get("orders")
            if order_list:
                _add_flag(flags_n, f.ORDER_HAS_ANY.value)
                _remove_flag(flags_n, f.ORDER_NOT_ANY.value)
            else:
                _remove_flag(flags_n, f.ORDER_HAS_ANY.value)
                _add_flag(flags_n, f.ORDER_NOT_ANY.value)

    return _ret(flags_n, refs_n)

def on_acceso_select(payload: Dict[str, Any], flags: List[str], refs: Dict[str, Any]) -> Dict[str, Any]:
    """
    Handler para seleccionar un acceso (solo contexto).
    Actualiza selected_ctx con selected_access_id y, si está disponible en la lista,
    propaga direccion_id.
    """
    status = (payload.get("status") or "").lower()
    flags_n = list(flags or [])
    refs_n: Dict[str, Any] = dict(refs or {})

    def _find_access(acceso_id: str) -> Dict[str, Any]:
        if not acceso_id:
            return {}

        candidates: List[Dict[str, Any]] = []
        for ctx_key, list_key in (("access_ctx", "access_list"), ("accesses_ctx", "accesses")):
            ctx = refs_n.get(ctx_key) or {}
            if isinstance(ctx, dict) and isinstance(ctx.get(list_key), list):
                candidates.extend([i for i in ctx[list_key] if isinstance(i, dict)])

        for item in candidates:
            for k in ("acceso_id", "access_id", "id"):
                if str(item.get(k) or "") == str(acceso_id):
                    return item
        return {}

    if status == "ok":
        sel_ctx = dict(refs_n.get("selected_ctx") or {})
        sel_ctx.update(payload.get("selected_ctx") or {})

        acceso_id = sel_ctx.get("selected_access_id")
        if acceso_id:
            sel_ctx["acceso_id"] = acceso_id
            sel_ctx["access_id"] = acceso_id
            _add_flag(flags_n, f.ACCESS_SELECTED.value)
            _remove_flag(flags_n, f.ACCESS_NOT_SELECTED.value)

        access_info = _find_access(acceso_id)
        if access_info:
            addr_id = access_info.get("direccion_id")
            if addr_id:
                sel_ctx["selected_address_id"] = str(addr_id)

        refs_n["selected_ctx"] = sel_ctx

    if status != "ok":
        _remove_flag(flags_n, f.ACCESS_SELECTED.value)
        _add_flag(flags_n, f.ACCESS_NOT_SELECTED.value)

    return _ret(flags_n, refs_n)

def on_eliminar_orden(payload: Dict[str, Any], flags: List[str], refs: Dict[str, Any]) -> Dict[str, Any]:
    """
    Handler para cancelacion de ordenes.
    Limpia la seleccion de orden y actualiza listas en refs si existen.
    """
    status = (payload.get("status") or "").lower()
    flags_n = list(flags or [])
    refs_n: Dict[str, Any] = {}

    if status in {"ok", "already_current"}:
        orden_id = payload.get("orden_id") or payload.get("order_id")
        sel_ctx = refs.get("selected_ctx") or {}
        if not orden_id and isinstance(sel_ctx, dict):
            orden_id = sel_ctx.get("selected_order_id") or sel_ctx.get("orden_id") or sel_ctx.get("order_id")
        orden_id = str(orden_id) if orden_id else None

        # Limpia siempre la selección de orden para evitar estados desfasados.
        if isinstance(sel_ctx, dict):
            sel_ctx_new = dict(sel_ctx)
            sel_ctx_new.pop("selected_order_id", None)
            sel_ctx_new.pop("orden_id", None)
            sel_ctx_new.pop("order_id", None)
            refs_n["selected_ctx"] = sel_ctx_new

        remaining_counts: List[int] = []
        if orden_id:
            for ctx_key, list_key in (("order_ctx", "order_list"), ("orders_ctx", "orders")):
                ctx = refs.get(ctx_key)
                if isinstance(ctx, dict) and isinstance(ctx.get(list_key), list):
                    old_list = ctx.get(list_key) or []
                    new_list = []
                    for item in old_list:
                        item_id = None
                        if isinstance(item, dict):
                            for k in ("order_id", "orden_id", "id", "id_orden"):
                                if item.get(k):
                                    item_id = str(item.get(k))
                                    break
                        else:
                            try:
                                item_id = str(item)
                            except Exception:
                                item_id = None
                        if item_id == orden_id:
                            continue
                        new_list.append(item)
                    remaining_counts.append(len(new_list))
                    if len(new_list) != len(old_list):
                        ctx_new = dict(ctx)
                        ctx_new[list_key] = new_list
                        refs_n[ctx_key] = ctx_new

        if remaining_counts:
            if any(c > 0 for c in remaining_counts):
                _add_flag(flags_n, f.ORDER_HAS_ANY.value)
                _remove_flag(flags_n, f.ORDER_NOT_ANY.value)
            else:
                _remove_flag(flags_n, f.ORDER_HAS_ANY.value)
                _add_flag(flags_n, f.ORDER_NOT_ANY.value)

        _remove_flag(flags_n, f.ORDER_SELECTED.value)
        _add_flag(flags_n, f.ORDER_NOT_SELECTED.value)

    return _ret(flags_n, refs_n)

def on_eliminar_acceso(payload: Dict[str, Any], flags: List[str], refs: Dict[str, Any]) -> Dict[str, Any]:
    """
    Handler para cancelar accesos.
    Limpia la selección de acceso y listas si existen.
    """
    status = (payload.get("status") or "").lower()
    flags_n = list(flags or [])
    refs_n: Dict[str, Any] = {}

    if status in {"ok", "already_current"}:
        acceso_id = payload.get("acceso_id") or payload.get("access_id")
        sel_ctx = refs.get("selected_ctx") or {}
        if not acceso_id and isinstance(sel_ctx, dict):
            acceso_id = (
                sel_ctx.get("selected_access_id")
                or sel_ctx.get("acceso_id")
                or sel_ctx.get("access_id")
            )
        acceso_id = str(acceso_id) if acceso_id else None

        if isinstance(sel_ctx, dict):
            sel_ctx_new = dict(sel_ctx)
            if not acceso_id or sel_ctx_new.get("selected_access_id") == acceso_id:
                sel_ctx_new.pop("selected_access_id", None)
                sel_ctx_new.pop("acceso_id", None)
                sel_ctx_new.pop("access_id", None)
                refs_n["selected_ctx"] = sel_ctx_new

        remaining_counts: List[int] = []
        if acceso_id:
            for ctx_key, list_key in (("access_ctx", "access_list"), ("accesses_ctx", "accesses")):
                ctx = refs.get(ctx_key)
                if isinstance(ctx, dict) and isinstance(ctx.get(list_key), list):
                    old_list = ctx.get(list_key) or []
                    new_list = []
                    for item in old_list:
                        item_id = None
                        if isinstance(item, dict):
                            for k in ("acceso_id", "access_id", "id"):
                                if item.get(k):
                                    item_id = str(item.get(k))
                                    break
                        else:
                            try:
                                item_id = str(item)
                            except Exception:
                                item_id = None
                        if item_id == acceso_id:
                            continue
                        new_list.append(item)
                    remaining_counts.append(len(new_list))
                    if len(new_list) != len(old_list):
                        ctx_new = dict(ctx)
                        ctx_new[list_key] = new_list
                        refs_n[ctx_key] = ctx_new

    return _ret(flags_n, refs_n)


def on_actualizar_acceso(payload: Dict[str, Any], flags: List[str], refs: Dict[str, Any]) -> Dict[str, Any]:
    """
    Handler para actualizar accesos.
    Mantiene la selección y refresca los datos del acceso en las vistas si vienen en payload.
    """
    status = (payload.get("status") or "").lower()
    flags_n = list(flags or [])
    refs_n: Dict[str, Any] = {}

    if status in {"ok", "already_current"}:
        acceso_id = payload.get("acceso_id") or payload.get("access_id")
        access_obj = payload.get("access") or {}

        _add_flag(flags_n, f.ACCESS_SELECTED.value)
        _remove_flag(flags_n, f.ACCESS_NOT_SELECTED.value)
        _add_flag(flags_n, f.ACCESS_HAS_ANY.value)
        _remove_flag(flags_n, f.ACCESS_NOT_ANY.value)

        sel_ctx = dict((refs.get("selected_ctx") or {}))
        if acceso_id:
            sel_ctx["selected_access_id"] = str(acceso_id)
            sel_ctx["acceso_id"] = str(acceso_id)
            sel_ctx["access_id"] = str(acceso_id)
        if sel_ctx:
            refs_n["selected_ctx"] = sel_ctx

        if access_obj:
            for ctx_key, list_key in (("access_ctx", "access_list"), ("accesses_ctx", "accesses")):
                ctx_old = refs.get(ctx_key) or {}
                if isinstance(ctx_old, dict) and isinstance(ctx_old.get(list_key), list):
                    new_list: List[Dict[str, Any]] = []
                    for item in ctx_old[list_key]:
                        if not isinstance(item, dict):
                            new_list.append(item)
                            continue
                        item_id = None
                        for k in ("acceso_id", "access_id", "id"):
                            if item.get(k):
                                item_id = str(item.get(k))
                                break
                        if acceso_id and item_id == str(acceso_id):
                            new_list.append(dict(access_obj))
                        else:
                            new_list.append(item)
                    ctx_new = dict(ctx_old)
                    ctx_new[list_key] = new_list
                    refs_n[ctx_key] = ctx_new

    return _ret(flags_n, refs_n)


###NO ACTUALIZO, PORQUE NO SE USA.  
def on_orden_upsert(payload: Dict[str, Any], flags: List[str], refs: Dict[str, Any]) -> Dict[str, Any]:
    """
    Handler unificado para orden_upsert_tool:
    Solo absorbe campos del payload de ORDEN y actualiza flags/refs. No inyecta args.
    (Sin drafts de cuenta/dirección; esas views las gestionan sus tools propias.)
    """
    status = (payload.get("status") or "").lower()
    flags_n = list(flags)
    #efs_n = copy.deepcopy(refs)
    refs_n : Dict[str, Any] = {}

    def _absorb_from(container: Dict[str, Any]) -> None:
        if not isinstance(container, dict):
            return

        if container.get("draft_cuenta"):
            refs_n["draft_cuenta"] = container["draft_cuenta"]
            _add_flag(flags_n, "account_available")
        if container.get("draft_direccion"):
            refs_n["draft_direccion"] = container["draft_direccion"]
            _add_flag(flags_n, "address_available")
        # Solo orden + servicios
        if container.get("draft_orden"):
            refs_n["draft_orden"] = container["draft_orden"]
            _add_flag(flags_n, "order_available")

        ds = container.get("draft_servicios") or container.get("servicios")
        if ds:
            refs_n["draft_servicios"] = ds
            _add_flag(flags_n, "order_available")

        sid = container.get("selected_direccion_id") or container.get("direccion_id")
        if sid and "draft_direccion" not in refs_n:
            refs_n["draft_direccion"] = {"id": str(sid)}
            _add_flag(flags_n, "address_available")
            
        for fl in (container.get("set_flags") or []):
            if isinstance(fl, str):
                _add_flag(flags_n, fl)

    # 1) Absorbe cualquier draft/set_flags directo del payload (en cualquier estado)
    _absorb_from(payload)

    # 2) Estados
    if status in {"require_confirmation", "pending_confirmation"}:
        _add_flag(flags_n, "pending_confirmation")
        _add_flag(flags_n, "awaiting_user_input")

        prev = payload.get("preview") or {}
        refs_n["preview_create_orden"] = prev
        if payload.get("message"):
            refs_n["ask_create_orden_message"] = payload["message"]

        _absorb_from(prev)
        _after_status(flags_n, refs_n, status)
        return {"flags": flags_n, "refs": refs_n}

    if status == "need_more_data":
        _add_flag(flags_n, "awaiting_user_input")
        if payload.get("missing") is not None:
            refs_n["missing_create_orden"] = payload.get("missing")
        if payload.get("message"):
            refs_n["ask_create_orden_message"] = payload.get("message")
        if payload.get("options") is not None:
            refs_n["create_orden_options"] = payload.get("options")
        _after_status(flags_n, refs_n, status)
        return {"flags": flags_n, "refs": refs_n}

    if status in {"ok", "already_current"}:
        has_ids = payload.get("orden_id") and payload.get("cuenta_id") and payload.get("direccion_id")
        if has_ids:
            _add_flag(flags_n, f.ORDER_HAS_ANY)
            del_flag(flags_n,f.ADDR_HAS_SELECTED.value)
            del_flag(flags_n,f.ACCOUNT_SELECTED.value)

            if payload.get("echo"):
                refs_n["create_orden_echo"] = payload["echo"]

        return {"flags": flags_n, "refs": refs_n}
    elif status == 'error':
        logger.error("on_create_orden error payload:%s",payload,extra={"pretty":True})
        #lear_pending({flags_n,refs_n})
        del_flag(flags_n,f.ADDR_HAS_SELECTED.value)
        del_flag(flags_n,f.ACCOUNT_SELECTED.value)


    #after_status(flags_n, refs_n, status)
    return {"flags": flags_n, "refs": refs_n}



# ========== Registro de handlers por NOMBRE DE TOOL ==========

POST_TOOL_HANDLERS: Dict[str, Callable[[Dict[str, Any], List[str], Dict[str, Any]], Dict[str, Dict[str, Any]]]] = {
    # Flags / workflows
    "actualizar_flags_tool": on_actualizar_flags,
    "actualizar_refs_tool": on_actualizar_refs,
    "crear_fechahora_tool": on_crear_fechahora,
    "cancelar_procedimiento_tool": on_cancelar_procedimiento,
    # Usuario
    "actualizar_usuario_tool": on_update_user,
    # Direcciones
    "consultar_direccion_tool": on_address_list,
    "seleccionar_direccion_tool": on_address_select,
    "crear_direccion_tool": on_address_create,
    "actualizar_direccion_tool": on_address_update,

    # Cuenta
    "seleccionar_cuenta_tool": on_select_account,   # activa account_selected
    "actualizar_cuenta_tool": on_update_account,   # activa account_selected
    "crear_cuenta_tool": on_select_account,   # alta → marca seleccionado
    

    # Órdenes (unificada)
    "crear_orden_tool": on_create_orden,
    "actualizar_orden_tool": on_update_orden,
    "seleccionar_orden_tool": on_orden_select,
    "eliminar_orden_tool": on_eliminar_orden,
    # Accesos
    "crear_acceso_tool": on_crear_acceso,
    "seleccionar_acceso_tool": on_acceso_select,
    "eliminar_acceso_tool": on_eliminar_acceso,
    "actualizar_acceso_tool": on_actualizar_acceso,
    # Cuotas
    "listar_cuotas_tool": on_listar_cuotas,

    # Cotización
    "crear_cotizacion_tool": on_crear_cotizacion,

    # Si usas una tool de creación distinta, podrías registrar:
    # "tool_create_order": on_create_orden,  # <- solo si existe en tu catálogo
}
