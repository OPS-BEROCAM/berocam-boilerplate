# app/graph/post_tools_handlers.py
from __future__ import annotations
from app.utils.logger import logger
from typing import Any, Dict, List, Callable
import copy

from app.graph.flags import VALID_FLAGS as f
from app.graph.flags import add_flag, del_flag
from app.graph.confirm_flow import (
    get_pending, set_pending_collecting, clear_pending
)

# ================== Helpers comunes ==================

def _payload_dict(content: Any) -> Dict[str, Any]:
    if isinstance(content, dict):
        return content
    if isinstance(content, str):
        import json, ast
        try:
            return json.loads(content)
        except Exception:
            try:
                obj = ast.literal_eval(content)
                if isinstance(obj, dict):
                    return obj
            except Exception:
                pass
        return {"status": "raw", "text": content}
    return {"status": "raw", "value": content}


def _add_flag(flags: List[str], flag: str) -> None:
    if flag and flag not in flags:
        flags.append(flag)


def _remove_flag(flags: List[str], flag: str) -> None:
    if flag in flags:
        flags.remove(flag)


def _set_ref(refs: Dict[str, Any], key: str, value: Any) -> None:
    if value is not None:
        refs[key] = value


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
    if p.get("stage") == "confirm" and p.get("tool") == tool_name:
        clear_pending(state_view)
        del_flag(state_view, "confirmed")
        del_flag(state_view, "needs_confirmation")
        del_flag(state_view, "needs_params")
        del_flag(state_view,f.ADDR_HAS_SELECTED)
        del_flag(state_view,f.CLIENT_SELECTED)



        


def _ret(flags: List[str], refs: Dict[str, Any]) -> Dict[str, Any]:
    """Estandariza la respuesta del handler."""
    return {"flags": list(flags or []), "refs": dict(refs or {})}


def _capture_missing(refs: Dict[str, Any], kind: str, payload: Dict[str, Any]) -> None:
    """
    Guarda en refs tanto la lista de campos faltantes como un mensaje guiado para el LLM.
    kind ∈ {"cliente","direccion","orden"}.
    """
    missing = payload.get("missing")
    message = payload.get("message")
    if missing:
        refs[f"missing_{kind}"] = missing
    if message:
        refs[f"ask_{kind}_message"] = message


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


# ================== Handlers por tool ==================

def on_update_user(payload: Dict[str, Any], flags: List[str], refs: Dict[str, Any]) -> Dict[str, Any]:
    status = (payload.get("status") or "").lower()
    flags_n = list(flags)
    refs_n = copy.deepcopy(refs)

    if status != "already_current":
        if status == "ok":
            _add_flag(flags_n, f.USR_HAS_DATA_CONTACT)
            _remove_flag(flags_n, f.USR_WITHOUT_DATA_CONTACT)

            if cid := payload.get("contact_id"):
                refs_n["contact_id"] = cid

            # Campos actualizados y vista user_ctx (si llega)
            refs_n["user_updated_fields"] = payload.get("updated_fields", [])
            add_ctx = payload.get("user_ctx", {})
            refs_n["user_ctx"] = add_ctx

        elif status == "error":
            refs_n["last_error_kind"] = payload.get("kind")
            refs_n["last_error_code"] = payload.get("error_code") or payload.get("error")


        return _ret(flags_n, refs_n)


def on_address_list(payload: Dict[str, Any], flags: List[str], refs: Dict[str, Any]) -> Dict[str, Any]:
    """
    Espera: {"status":"ok","kind":"address_ctx","address_ctx":{"address_list":[...], ...}}
    """
    flags_n = list(flags)
    refs_n = copy.deepcopy(refs)

    status = payload.get("status")
    if status != "already_current":
        if status == "ok":
            add_ctx = payload.get("address_ctx", {}) or {}
            items = (add_ctx.get("address_list") or []) if isinstance(add_ctx, dict) else []
            refs_n["address_ctx"] = add_ctx

            if items:
                _add_flag(flags_n, f.ADDR_HAS_ANY)
                _remove_flag(flags_n, f.ADDR_NOT_ANY)
            else:
                _add_flag(flags_n, f.ADDR_NOT_ANY)
                _remove_flag(flags_n, f.ADDR_HAS_ANY)

        elif status == "error":
            refs_n["last_error_kind"] = payload.get("kind")
            refs_n["last_error_code"] = payload.get("error_code") or payload.get("error")

    return _ret(flags_n, refs_n)


def on_address_select(payload: Dict[str, Any], flags: List[str], refs: Dict[str, Any]) -> Dict[str, Any]:
    """
    Espera: {"status":"ok","kind":"address_select","address_ctx":{...}}
    """
    flags_n = list(flags)
    refs_n = copy.deepcopy(refs)

    status = payload.get("status") 
    add_ctx = payload.get("selected_ctx", {}) 
    logger.info("status:%s,selected_ctx:%s-payload:%s",status,add_ctx,payload,extra={"pretty":True})

    if status != "already_current":
        if status == "ok":
            refs_n["selected_ctx"] = add_ctx
            _add_flag(flags_n, f.ADDR_HAS_SELECTED)
            _remove_flag(flags_n, f.ADDR_HAS_ANY)
            _remove_flag(flags_n, f.ADDR_NOT_SELECTED)
            _remove_flag(flags_n, f.ADDR_NOT_ANY)

        elif status == "error":
            refs_n["last_error_kind"] = payload.get("kind")
            refs_n["last_error_code"] = payload.get("error_code") or payload.get("error")
            clear_pending({flags_n,refs_n})
            if add_ctx.get("selected_ctx"):
                _remove_flag(flags_n, f.ADDR_NOT_ANY)
                _add_flag(flags_n, f.ADDR_HAS_ANY)
            else:
                _remove_flag(flags_n, f.ADDR_HAS_ANY)
                _add_flag(flags_n, f.ADDR_NOT_ANY)

    return _ret(flags_n, refs_n)


def on_address_create(payload: Dict[str, Any], flags: List[str], refs: Dict[str, Any]) -> Dict[str, Any]:
    """
    Espera: {"status":"ok","kind":"address_create","address_ctx":{...}}
    """
    flags_n = list(flags)
    refs_n = copy.deepcopy(refs)
    add_ctx = payload.get("selected_ctx", {}) or {}

    status = payload.get("status")
    if status == "ok":
        refs_n["selected_ctx"] = add_ctx
        _add_flag(flags_n, f.ADDR_HAS_SELECTED)
        _add_flag(flags_n, f.ADDR_HAS_ANY)
        _remove_flag(flags_n, f.ADDR_NOT_SELECTED)
        _remove_flag(flags_n, f.ADDR_NOT_ANY)

    elif status == "error":
        clear_pending({flags_n,refs_n})
        refs_n["last_error_kind"] = payload.get("kind")
        refs_n["last_error_code"] = payload.get("error_code") or payload.get("error")
        _remove_flag(flags_n, f.ADDR_HAS_SELECTED)
        _add_flag(flags_n, f.ADDR_NOT_SELECTED)
        if (add_ctx.get("selected_ctx") or []):
            _remove_flag(flags_n, f.ADDR_NOT_ANY)
            _add_flag(flags_n, f.ADDR_HAS_ANY)

    return _ret(flags_n, refs_n)


def on_address_update(payload: Dict[str, Any], flags: List[str], refs: Dict[str, Any]) -> Dict[str, Any]:
    """
    Espera: {"status":"ok","kind":"address_update","address_ctx":{...}}
    """
    flags_n = list(flags)
    refs_n = copy.deepcopy(refs)
    add_ctx = payload.get("selected_ctx", {}) or {}

    status = payload.get("status")
    if status != "already_current":
        if status == "ok":
            refs_n["selected_ctx"] = add_ctx
            _add_flag(flags_n, f.ADDR_HAS_SELECTED)
            _add_flag(flags_n, f.ADDR_HAS_ANY)
            _remove_flag(flags_n, f.ADDR_NOT_SELECTED)
            _remove_flag(flags_n, f.ADDR_NOT_ANY)

        elif status == "error":
            clear_pending({flags_n,refs_n})
            refs_n["last_error_kind"] = payload.get("kind")
            refs_n["last_error_code"] = payload.get("error_code") or payload.get("error")
            _remove_flag(flags_n, f.ADDR_HAS_SELECTED)
            _add_flag(flags_n, f.ADDR_NOT_SELECTED)
            if (add_ctx.get("selected_ctx") or []):
                _remove_flag(flags_n, f.ADDR_NOT_ANY)
                _add_flag(flags_n, f.ADDR_HAS_ANY)

    return _ret(flags_n, refs_n)


def on_validate_client(payload: Dict[str, Any], flags: List[str], refs: Dict[str, Any]) -> Dict[str, Any]:
    """
    Espera: {"status":"ok","kind":"client_select","client_ctx":{...}}
    Activa únicamente client_selected (selección explícita/alta).
    """
    flags_n = list(flags)
    refs_n = copy.deepcopy(refs)

    status = payload.get("status")
    add_ctx = payload.get("selected_ctx", {}) or {}
    
    if status != "already_current":

        if status == "ok":
            refs_n["client_ctx"] = add_ctx
            _add_flag(flags_n, f.CLIENT_SELECTED)
            _add_flag(flags_n, f.PRINCIPAL_VALIDATED)
            _remove_flag(flags_n, f.CLIENT_NOT_SELECTED)
            _remove_flag(flags_n, f.PRINCIPAL_NOT_VALIDATED)

        elif status == "error":
            clear_pending({flags_n,refs_n})
            refs_n["last_error_kind"] = payload.get("kind")
            refs_n["last_error_code"] = payload.get("error_code") or payload.get("error")
            _remove_flag(flags_n, f.CLIENT_SELECTED)
            

    return _ret(flags_n, refs_n)

def on_select_client(payload: Dict[str, Any], flags: List[str], refs: Dict[str, Any]) -> Dict[str, Any]:
    """
    Espera: {"status":"ok","kind":"client_select","client_ctx":{...}}
    Activa únicamente client_selected (selección explícita/alta).
    """
    flags_n = list(flags)
    refs_n = copy.deepcopy(refs)

    status = payload.get("status")
    add_ctx = payload.get("selected_ctx", {}) or {}
    
    if status != "already_current":
        if status == "ok":
            refs_n["selected_ctx"] = add_ctx
            _add_flag(flags_n, f.CLIENT_SELECTED)
            _remove_flag(flags_n, f.CLIENT_NOT_SELECTED)
        elif status == "error":
            clear_pending({flags_n,refs_n})
            refs_n["last_error_kind"] = payload.get("kind")
            refs_n["last_error_code"] = payload.get("error_code") or payload.get("error")
            _remove_flag(flags_n, f.CLIENT_SELECTED)
            _add_flag(flags_n, f.CLIENT_NOT_SELECTED)

    return _ret(flags_n, refs_n)


def on_update_client(payload: Dict[str, Any], flags: List[str], refs: Dict[str, Any]) -> Dict[str, Any]:
    """
    Espera: {"status":"ok","kind":"client_update","client_ctx":{...},"is_principal":bool?}
    Activa únicamente client_selected tras update correcto.
    """
    flags_n = list(flags)
    refs_n = copy.deepcopy(refs)

    status = payload.get("status")
    add_ctx = payload.get("selected_ctx", {}) or {}
    principal = payload.get("is_principal")

    if status != "already_current":
        if status == "ok":
            refs_n["selected_ctx"] = add_ctx
            _add_flag(flags_n, f.CLIENT_SELECTED)
            _remove_flag(flags_n, f.CLIENT_NOT_SELECTED)
            if principal:
                _remove_flag(flags_n, f.PRINCIPAL_NOT_VALIDATED)
        elif status == "error":
            clear_pending({flags_n,refs_n})
            refs_n["last_error_kind"] = payload.get("kind")
            refs_n["last_error_code"] = payload.get("error_code") or payload.get("error")
        

    return _ret(flags_n, refs_n)




# ===== Handlers de órdenes (sin inyección de argumentos) =====

def on_create_orden(payload: Dict[str, Any], flags: List[str], refs: Dict[str, Any]) -> Dict[str, Any]:
    """
    Handler opcional para una tool de creación de orden.
    Solo refleja el payload en flags/refs. No sintetiza ni añade args.
    """
    status = (payload.get("status") or "").lower()
    flags_n = list(flags)
    refs_n = copy.deepcopy(refs)
    if status in {"require_confirmation", "pending_confirmation"}:
        _add_flag(flags_n, "pending_confirmation")
        _add_flag(flags_n, "awaiting_user_input")
        prev = payload.get("preview") or {}
        _set_ref(refs_n, "preview_create_orden", prev)
        _set_ref(refs_n, "ask_create_orden_message", payload.get("message"))

    elif status == "need_more_data":
        _add_flag(flags_n, "awaiting_user_input")
        _set_ref(refs_n, "missing_create_orden", payload.get("missing"))
        _set_ref(refs_n, "ask_create_orden_message", payload.get("message"))

    elif status in {"ok", "already_current"}:
        has_ids = payload.get("orden_id") and payload.get("cliente_id") and payload.get("direccion_id")
        if has_ids:
            _remove_flag(flags_n, "pending_confirmation")
            _remove_flag(flags_n, "awaiting_user_input")
            _add_flag(flags_n, "orden_creada")
            _add_flag(flags_n, "client_available")
            _add_flag(flags_n, "address_available")
            _add_flag(flags_n, "order_available")

            _remove_flag(flags_n, "without_address")
            _remove_flag(flags_n, "missing_address")
            _remove_flag(flags_n, "without_services")

            _set_ref(refs_n, "cliente_id", payload.get("cliente_id"))
            _set_ref(refs_n, "direccion_id", payload.get("direccion_id"))
            _set_ref(refs_n, "orden_id", payload.get("orden_id"))
            _set_ref(refs_n, "contacto_id", payload.get("contacto_id"))

            if payload.get("echo"):
                refs_n["create_orden_echo"] = payload["echo"]

        elif status == 'error':
            clear_pending()

    _after_status(flags_n, refs_n, status)
    # Si registras este handler para una tool concreta, y quieres limpiar pending en 'ok':
    # _cleanup_after_write_if_ok("<NOMBRE_DE_TU_TOOL>", payload, flags_n, refs_n)
    return {"flags": flags_n, "refs": refs_n}

def on_orden_select(payload: Dict[str, Any], flags: List[str], refs: Dict[str, Any]) -> Dict[str, Any]:
    """
    Handler opcional para una tool de creación de orden.
    Solo refleja el payload en flags/refs. No sintetiza ni añade args.
    """
    status = (payload.get("status") or "").lower()
    flags_n = list(flags)
    refs_n = copy.deepcopy(refs)

    
    if status != "already_current":
        if status =="ok" :
            _add_flag(flags_n,f.ORDER_SELECTED )
            _remove_flag(flags_n, f.ORDER_HAS_ANY)
            add_ctx = payload.get("selected_ctx", {})
            refs_n["selected_ctx"] = add_ctx
            
        elif refs_n["order_ctx"].ger("order_list",{}):
            add_flag(flags_n,f.ORDER_HAS_ANY)
            _remove_flag(flags_n, f.ORDER_NOT_ANY)
        else:
            _remove_flag(flags_n, f.ORDER_HAS_ANY)
            _add_flag(flags_n,f.ORDER_NOT_ANY)
         
    return {"flags": flags_n, "refs": refs_n}




def on_orden_upsert(payload: Dict[str, Any], flags: List[str], refs: Dict[str, Any]) -> Dict[str, Any]:
    """
    Handler unificado para orden_upsert_tool:
    Solo absorbe campos del payload de ORDEN y actualiza flags/refs. No inyecta args.
    (Sin drafts de cliente/dirección; esas views las gestionan sus tools propias.)
    """
    status = (payload.get("status") or "").lower()
    flags_n = list(flags)
    refs_n = copy.deepcopy(refs)

    def _absorb_from(container: Dict[str, Any]) -> None:
        if not isinstance(container, dict):
            return

        if container.get("draft_cliente"):
                    refs_n["draft_cliente"] = container["draft_cliente"]
                    _add_flag(flags_n, "client_available")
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
        has_ids = payload.get("orden_id") and payload.get("cliente_id") and payload.get("direccion_id")
        if has_ids:
            _remove_flag(flags_n, "pending_confirmation")
            _remove_flag(flags_n, "awaiting_user_input")

            _add_flag(flags_n, "orden_creada")
            _add_flag(flags_n, "client_available")
            _add_flag(flags_n, "address_available")
            _add_flag(flags_n, "order_available")

            _remove_flag(flags_n, "without_address")
            _remove_flag(flags_n, "missing_address")
            _remove_flag(flags_n, "without_services")

            _set_ref(refs_n, "cliente_id", payload.get("cliente_id"))
            _set_ref(refs_n, "direccion_id", payload.get("direccion_id"))
            _set_ref(refs_n, "orden_id", payload.get("orden_id"))
            _set_ref(refs_n, "contacto_id", payload.get("contacto_id"))
            if payload.get("echo"):
                refs_n["create_orden_echo"] = payload["echo"]

        _after_status(flags_n, refs_n, status)
        _cleanup_after_write_if_ok("orden_upsert_tool", payload, flags_n, refs_n)
        return {"flags": flags_n, "refs": refs_n}
    elif status == 'error':
        clear_pending({flags_n,refs_n})
        del_flag(flags_n,f.ADDR_HAS_SELECTED)
        del_flag(flags_n,f.CLIENT_SELECTED)


    _after_status(flags_n, refs_n, status)
    return {"flags": flags_n, "refs": refs_n}



# ========== Registro de handlers por NOMBRE DE TOOL ==========

POST_TOOL_HANDLERS: Dict[str, Callable[[Dict[str, Any], List[str], Dict[str, Any]], Dict[str, Dict[str, Any]]]] = {
    # Usuario
    "tool_update_user": on_update_user,

    # Direcciones
    "tool_list_user_addresses": on_address_list,
    "tool_select_address": on_address_select,
    "tool_create_address": on_address_create,
    "tool_update_address": on_address_update,

    # Cliente
    "tool_select_client": on_select_client,   # activa client_selected
    "tool_update_client": on_update_client,   # activa client_selected
    "tool_create_client": on_select_client,   # alta → marca seleccionado
    "tool_validate_principal_client": on_validate_client,   # alta → marca seleccionado

    # Órdenes (unificada)
    "orden_upsert_tool": on_create_orden,
    "update_orden_tool": on_create_orden,
    "order_select_tool": on_orden_select,

    # Si usas una tool de creación distinta, podrías registrar:
    # "tool_create_order": on_create_orden,  # <- solo si existe en tu catálogo
}
