# app/graph/post_tools_handlers.py
# app/graph/post_tools_handlers.py
from __future__ import annotations
from typing import  Any
from app.graph.flags import VALID_FLAGS as f
from app.graph.flags import merge_flags
from collections.abc import Callable
from typing import Any, Dict, Optional, List
from app.graph.flags import add_flag, del_flag, has_flag
from app.graph.confirm_flow import (
    get_pending, set_pending_collecting, set_pending_confirm, clear_pending
)
import copy
# ================== Helpers comunes ==================

def _payload_dict(content: Any) -> Dict[str, Any]:
    if isinstance(content, dict):
        return content
    if isinstance(content, str):
        import json, ast
        try:
            return json.loads(content)
        except Exception:
            # intento seguro para strings tipo "{'status': 'ok', ...}"
            try:
                obj = ast.literal_eval(content)
                if isinstance(obj, dict):
                    return obj
            except Exception:
                pass
        return {"status": "raw", "text": content}
    return {"status": "raw", "value": content}




def _add_flag(flags: list[str], flag: str) -> None:
    if flag and flag not in flags:
        flags.append(flag)


def _remove_flag(flags: list[str], flag: str) -> None:
    if flag in flags:
        flags.remove(flag)


def _set_ref(refs: Dict[str, Any], key: str, value: Any) -> None:
    if value is not None:
        refs[key] = value

def _cleanup_after_write_if_ok(tool_name: str, payload: Dict[str, Any], flags: List[str], refs: Dict[str, Any]) -> None:
    """
    Tras ejecutar una WRITE confirmada y exitosa (status='ok'),
    limpia pending_info y flags de confirmación.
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


def _after_status(flags: list[str], refs: Dict[str, Any], status: str) -> None:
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

def on_update_user(payload: Dict[str, Any], flags: list[str], refs: Dict[str, Any]) -> Dict[str, Any]:
    status = (payload.get("status") or "").lower()

    flags_n = list(flags)
    refs_n = copy.deepcopy(refs)
     
    if status == "ok":
        _add_flag(flags_n,f.USR_HAS_DATA_CONTACT )
        _remove_flag(flags_n, f.USR_WITHOUT_DATA_CONTACT)
        if cid := payload.get("contact_id"):
            refs["contact_id"] = cid

        # Opcional: qué campos se actualizaron
        refs["user_updated_fields"] = payload.get("updated_fields", [])
        #View actualizada del user_ctx
        add_ctx = payload.get("user_ctx",{})
        # Persistimos último listado
        refs_n["user_ctx"] = add_ctx


    elif status == "error":
        refs["last_error_kind"] = payload.get("kind")
        refs["last_error_code"] = payload.get("error_code") or payload.get("error")
        # Puedes marcar un flag genérico de fallo si lo usas
        # flags = merge_flags(flags, add=[f.TOOL_LAST_FAILED])  # si existe

    
    return _ret(flags_n,refs_n) 

def on_address_list(payload: dict[str, Any], flags: list[str], refs: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """
    {"status":"ok","kind":"address_ctx"{"address_list":[...], }

    """
    
    flags_n = list(flags)
    refs_n = copy.deepcopy(refs)

    status = payload.get("status")
     
    if status == "ok":
        add_ctx = payload.get("address_ctx",{})
        items = add_ctx.get("address_list", []) or []
         

        # Persistimos último listado
        refs_n["address_ctx"] = add_ctx


        # Flag: hay direcciones?
        if items:
            _add_flag(flags_n,f.ADDR_HAS_ANY)
            _remove_flag(flags_n, f.ADDR_NOT_ANY)
        else:
            _add_flag(flags_n,f.ADDR_NOT_ANY)
            _remove_flag(flags_n, f.ADDR_HAS_ANY)
         
    elif status == "error":
        refs_n["last_error_kind"] = payload.get("kind")
        refs_n["last_error_code"] = payload.get("error_code") or payload.get("error")
    
    
    return _ret(flags_n,refs_n) 


def on_address_select(payload: dict[str, Any], flags: list[str], refs: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """
    {"status":"ok","kind":"address_select",
     "selected_address_id":"...","address_ctx":{"selected_client_id":"...","selected_address":{...}},"updated_fields":[]}
    """
    flags_n = list(flags)
    refs_n = copy.deepcopy(refs)

    status = payload.get("status")
    add_ctx = payload.get("address_ctx",{})
    if status == "ok":
        refs_n["address_ctx"] = add_ctx 
        _add_flag(flags_n,f.ADDR_HAS_SELECTED)
        _add_flag(flags_n,f.ADDR_HAS_ANY)
        _remove_flag(flags_n,f.ADDR_NOT_SELECTED)
        _remove_flag(flags_n,f.ADDR_NOT_ANY) 
    elif status == "error":
        refs_n["last_error_kind"] = payload.get("kind")
        refs_n["last_error_code"] = payload.get("error_code") or payload.get("error")
        _remove_flag(flags_n,f.ADDR_HAS_SELECTED)
        _add_flag(flags_n,f.ADDR_NOT_SELECTED)
        if add_ctx["address_list"]:
            _remove_flag(flags_n,f.ADDR_NOT_ANY)
            _add_flag(flags_n,f.ADDR_HAS_ANY)
    
    return _ret(flags_n,refs_n)


def on_address_create(payload: dict[str, Any], flags: list[str], refs: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """
    {"status":"ok","kind":"address_create",
     "cliente_id":"...","address_ctx":{selected_address_id":"...","selected_address":{...}...},"updated_fields":["created"]}
    """

    flags_n = list(flags)
    refs_n = copy.deepcopy(refs)
    add_ctx = payload.get("address_ctx",{})
    status = payload.get("status")
    if status == "ok":
        refs_n["address_ctx"] = add_ctx 
        _add_flag(flags_n,f.ADDR_HAS_SELECTED)
        _add_flag(flags_n,f.ADDR_HAS_ANY)
        _remove_flag(flags_n,f.ADDR_NOT_SELECTED)
        _remove_flag(flags_n,f.ADDR_NOT_ANY) 
  

    elif status == "error":
        refs_n["last_error_kind"] = payload.get("kind")
        refs_n["last_error_code"] = payload.get("error_code") or payload.get("error")
        _remove_flag(flags_n,f.ADDR_HAS_SELECTED)
        _add_flag(flags_n,f.ADDR_NOT_SELECTED)
        if add_ctx["address_list"]:
            _remove_flag(flags_n,f.ADDR_NOT_ANY)
            _add_flag(flags_n,f.ADDR_HAS_ANY)  
    
    
    return {"flags": flags_n, "refs": refs_n}


def on_address_update(payload: dict[str, Any], flags: list[str], refs: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """
    {"status":"ok","kind":"address_update", "address_ctx": {
     "selected_address_id":"...","selected_client_id":"..."},"updated_fields":[...],"direccion":{...}}
    """
    flags_n = list(flags)
    refs_n = copy.deepcopy(refs)
    add_ctx = payload.get("address_ctx",{})
    status = payload.get("status")
    if status == "ok":
        refs_n["address_ctx"] = add_ctx 
        _add_flag(flags_n,f.ADDR_HAS_SELECTED)
        _add_flag(flags_n,f.ADDR_HAS_ANY)
        _remove_flag(flags_n,f.ADDR_NOT_SELECTED)
        _remove_flag(flags_n,f.ADDR_NOT_ANY)         # Si la tool te devuelve un ID distinto de cliente (movida de dirección), ya quedó reflejado arriba.

    elif status == "error":
        refs_n["last_error_kind"] = payload.get("kind")
        refs_n["last_error_code"] = payload.get("error_code") or payload.get("error")
        _remove_flag(flags_n,f.ADDR_HAS_SELECTED)
        _add_flag(flags_n,f.ADDR_NOT_SELECTED)
        if add_ctx["address_list"]:
            _remove_flag(flags_n,f.ADDR_NOT_ANY)
            _add_flag(flags_n,f.ADDR_HAS_ANY)  
    
     
    
    return {"flags": flags_n, "refs": refs_n}


def on_select_client(payload: dict[str, Any], flags: list[str], refs: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """
    {"status":"ok",
            "status": "ok",
            "kind": "client_select",
            "client_ctx": {
                "selected_client_id": str(cliente.id),
                "selected_client": self._to_read(cliente),
            },"""
    
    flags_n = list(flags)
    refs_n = copy.deepcopy(refs)

    status = payload.get("status")
    add_ctx = payload.get("client_ctx",{})
    if status == "ok":
        refs_n["client_ctx"] = add_ctx 
        _add_flag(flags_n,"client_selected")
        _remove_flag(flags_n,"client_not_selected")
    elif status == "error":
        refs_n["last_error_kind"] = payload.get("kind")
        refs_n["last_error_code"] = payload.get("error_code") or payload.get("error")
        _remove_flag(flags_n,"client_selected")
        _add_flag(flags_n,"client_not_selected")
    
    return _ret(flags_n,refs_n)


def on_update_client(payload: dict[str, Any], flags: list[str], refs: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """
    {"status":"ok",
            "status": "ok",
            "kind": "client_select",
            "client_ctx": {
                "selected_client_id": str(cliente.id),
                "selected_client": self._to_read(cliente),
            },"""
    
    flags_n = list(flags)
    refs_n = copy.deepcopy(refs)

    status = payload.get("status")
    add_ctx = payload.get("client_ctx",{})
    principal = payload.get("is_principal")
    if status == "ok":
        refs_n["client_ctx"] = add_ctx 
        _add_flag(flags_n,"client_selected")
        _remove_flag(flags_n,"client_not_selected")
        if principal:
            _remove_flag(flags_n,"principal_not_updated")
    elif status == "error":
        refs_n["last_error_kind"] = payload.get("kind")
        refs_n["last_error_code"] = payload.get("error_code") or payload.get("error")

        _remove_flag(flags_n,"client_selected")
        _add_flag(flags_n,"client_not_selected")
    
    return _ret(flags_n,refs_n)



# =========================================
# Handler: confirm_tool (sistema / no write)
# =========================================
def on_confirm_tool(payload: Dict[str, Any], flags: List[str], refs: Dict[str, Any]) -> Dict[str, Any]:
    """
    Pliega el resultado de confirm_tool:
      - cancelled → limpia pending y flags
      - revised   → pasa a collecting con tool/args nuevos; strip revalidará
      - confirmed → marca 'confirmed'; strip permitirá la write si coincide tool+args
    """
    flags = list(flags or [])
    refs = dict(refs or {})
    status = (payload or {}).get("status")

    state_view = {"refs": refs, "flags": flags}

    if status == "cancelled":
        clear_pending(state_view)
        del_flag(state_view, "confirmed")
        del_flag(state_view, "needs_confirmation")
        del_flag(state_view, "needs_params")

    elif status == "revised":
        p = get_pending(state_view) or {}
        new_tool = payload.get("tool", p.get("tool", ""))
        new_args = payload.get("args", p.get("args", {}))
        set_pending_collecting(state_view, new_tool, new_args, missing=[])
        del_flag(state_view, "confirmed")

    elif status == "confirmed":
        add_flag(state_view, "confirmed")
        add_flag(state_view, "needs_confirmation")
        del_flag(state_view, "needs_params")

    return _ret(flags, refs)


def on_create_orden(payload: Dict[str, Any], flags: list[str], refs: Dict[str, Any]):
    status = (payload.get("status") or "").lower()


    if status in {"require_confirmation", "pending_confirmation"}:
        _add_flag(flags, "pending_confirmation")
        _add_flag(flags, "awaiting_user_input")
        
        # guardar preview y mensaje
        prev = payload.get("preview") or {}
        _set_ref(refs, "preview_create_orden", prev)
        _set_ref(refs, "ask_create_orden_message", payload.get("message"))
        
        if "cliente" in prev:
            refs["draft_cliente"] = prev["cliente"]
            _add_flag(flags, "client_available")
        if "direccion" in prev:
            refs["draft_direccion"] = prev["direccion"]
            _add_flag(flags, "address_available")
        if "servicios" in prev:
            refs["draft_servicios"] = prev["servicios"]
            _add_flag(flags, "order_available")    
                
        _after_status(flags, refs, status)
        
        return {"flags": flags, "refs": refs}
    
    if status == "need_more_data":
        _add_flag(flags, "awaiting_user_input")
        _set_ref(refs, "missing_create_orden", payload.get("missing"))
        _set_ref(refs, "ask_create_orden_message", payload.get("message"))
        _after_status(flags, refs, status)
        return {"flags": flags, "refs": refs}

    if status in {"ok", "already_current"}:
        # SOLO consideramos "orden creada" si vienen IDs reales:
        if not (payload.get("orden_id") and payload.get("cliente_id") and payload.get("direccion_id")):
            _after_status(flags, refs, status)
            return {"flags": flags, "refs": refs}
        _remove_flag(flags, "pending_confirmation")
        _remove_flag(flags, "awaiting_user_input")
        _add_flag(flags, "orden_creada")
        _add_flag(flags, "client_available")
        _add_flag(flags, "address_available")
        _add_flag(flags, "order_available")
        # compat: elimina negativos
        _remove_flag(flags, "without_address")
        _remove_flag(flags, "missing_address")
        _remove_flag(flags, "without_services")
        # refs con ids
        _set_ref(refs, "cliente_id", payload.get("cliente_id"))
        _set_ref(refs, "direccion_id", payload.get("direccion_id"))
        _set_ref(refs, "orden_id", payload.get("orden_id"))
        _set_ref(refs, "contacto_id", payload.get("contacto_id"))

        if payload.get("echo"):
            refs["create_orden_echo"] = payload["echo"]

    # otros estados (need_more_data, error) también pasan por aquí
    _after_status(flags, refs, status)
    _cleanup_after_write_if_ok("orden_upsert_tool", payload, flags, refs)
    return {"flags": flags, "refs": refs}


def on_orden_upsert(payload: Dict[str, Any], flags: list[str], refs: Dict[str, Any]):
    """
    Handler unificado para orden_upsert_tool:
      - Absorbe draft_* (cliente/dirección/orden/servicios) y set_flags si vienen.
      - Maneja require_confirmation / need_more_data / ok.
      - En ok, si hay IDs -> marca orden creada y limpia pending confirm.
    """
    status = (payload.get("status") or "").lower()
    flags_n = list(flags)
    refs_n = copy.deepcopy(refs)

    def _absorb_from(container: Dict[str, Any]) -> None:
        if not isinstance(container, dict):
            return
        # draft_cliente / draft_direccion / draft_orden / draft_servicios|servicios
        if container.get("draft_cliente"):
            refs_n["draft_cliente"] = container["draft_cliente"]
            _add_flag(flags_n, "client_available")
        if container.get("draft_direccion"):
            refs_n["draft_direccion"] = container["draft_direccion"]
            _add_flag(flags_n, "address_available")
        if container.get("draft_orden"):
            refs_n["draft_orden"] = container["draft_orden"]
            _add_flag(flags_n, "order_available")
        # Acepta 'draft_servicios' o 'servicios' como draft
        ds = container.get("draft_servicios") or container.get("servicios")
        if ds:
            refs_n["draft_servicios"] = ds
            _add_flag(flags_n, "order_available")

        # Atajo: selected_direccion_id / direccion_id
        sid = container.get("selected_direccion_id") or container.get("direccion_id")
        if sid and "draft_direccion" not in refs_n:
            refs_n["draft_direccion"] = {"id": str(sid)}
            _add_flag(flags_n, "address_available")

        # set_flags explícitos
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

        # También absorbe draft_* que vengan dentro del preview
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

    # ok / already_current: puede venir de draft_ok o de persistencia.
    if status in {"ok", "already_current"}:
        has_ids = payload.get("orden_id") and payload.get("cliente_id") and payload.get("direccion_id")
        if has_ids:
            _remove_flag(flags_n, "pending_confirmation")
            _remove_flag(flags_n, "awaiting_user_input")

            _add_flag(flags_n, "orden_creada")
            _add_flag(flags_n, "client_available")
            _add_flag(flags_n, "address_available")
            _add_flag(flags_n, "order_available")

            # compat: elimina negativos
            _remove_flag(flags_n, "without_address")
            _remove_flag(flags_n, "missing_address")
            _remove_flag(flags_n, "without_services")

            # IDs y echo
            _set_ref(refs_n, "cliente_id", payload.get("cliente_id"))
            _set_ref(refs_n, "direccion_id", payload.get("direccion_id"))
            _set_ref(refs_n, "orden_id", payload.get("orden_id"))
            _set_ref(refs_n, "contacto_id", payload.get("contacto_id"))
            if payload.get("echo"):
                refs_n["create_orden_echo"] = payload["echo"]

        # Si no hay IDs, igual ya absorbimos draft_* arriba.
        _after_status(flags_n, refs_n, status)
        _cleanup_after_write_if_ok("orden_upsert_tool", payload, flags_n, refs_n)
        return {"flags": flags_n, "refs": refs_n}

    # Otros estados: solo marca awaiting_user_input si aplica y termina
    _after_status(flags_n, refs_n, status)
    return {"flags": flags_n, "refs": refs_n}



# def on_upsert_cliente_draft(payload: Dict[str, Any], flags: list[str], refs: Dict[str, Any]):
#     status = (payload.get("status") or "").lower()

#     if status in {"need_more_data", "require_fields", "error"}:
#         _add_flag(flags, "awaiting_user_input")
#         _capture_missing(refs, "cliente", payload)
#         _after_status(flags, refs, status)
#         return {"flags": flags, "refs": refs}

#     if status in {"ok", "already_current"} and payload.get("draft_cliente"):
#         refs["draft_cliente"] = payload["draft_cliente"]
#         _add_flag(flags, "client_available")
#         # compat
#         _remove_flag(flags, "missing_client")

#     _after_status(flags, refs, status)
#     _cleanup_after_write_if_ok("upsert_cliente_draft_tool", payload, flags, refs)
#     return {"flags": flags, "refs": refs}


# def on_upsert_direccion_draft(payload: Dict[str, Any], flags: list[str], refs: Dict[str, Any]):
#     status = (payload.get("status") or "").lower()

#     if status in {"need_more_data", "require_fields", "error"}:
#         _capture_missing(refs, "direccion", payload)
#         _after_status(flags, refs, status)
#         return {"flags": flags, "refs": refs}

#     if status in {"ok", "already_current"} and payload.get("draft_direccion"):
#         refs["draft_direccion"] = payload["draft_direccion"]
#         _add_flag(flags, "address_available")
#         # compat
#         _remove_flag(flags, "without_address")
#         _remove_flag(flags, "missing_address")

#     _after_status(flags, refs, status)
#     _cleanup_after_write_if_ok("upsert_direccion_draft_tool", payload, flags, refs)
#     return {"flags": flags, "refs": refs}


# def on_upsert_orden_draft(payload: Dict[str, Any], flags: list[str], refs: Dict[str, Any]):
#     status = (payload.get("status") or "").lower()

#     if status in {"need_more_data", "require_fields", "error"}:
#         _capture_missing(refs, "orden", payload)
#         _after_status(flags, refs, status)
#         return {"flags": flags, "refs": refs}

#     if status in {"ok", "already_current"} and payload.get("draft_orden"):
#         refs["draft_orden"] = payload["draft_orden"]
#         servicios = payload.get("servicios") or []
#         if servicios:
#             refs["draft_servicios"] = servicios
#             _add_flag(flags, "order_available")
#             _remove_flag(flags, "without_services")

#     _after_status(flags, refs, status)
#     _cleanup_after_write_if_ok("upsert_orden_draft_tool", payload, flags, refs) 
#     return {"flags": flags, "refs": refs}


# ========== Registro de handlers por NOMBRE DE TOOL ==========

POST_TOOL_HANDLERS: dict[str, Callable[[dict[str, Any], list[str], dict[str, Any]], dict[str, dict[str, Any]]]] = {
    # User
    "tool_update_user": on_update_user,  # ← corregido (antes ponías "update_user_tool")

    # Direcciones

    "tool_list_user_addresses": on_address_list,
    "tool_select_address": on_address_select,
    "tool_create_address": on_address_create,
    "tool_update_address": on_address_update,
    
    # (Unificada)
    "orden_upsert_tool": on_orden_upsert,
    "tool_select_client": on_select_client,
    "tool_update_client": on_update_client,
    "tool_create_client": on_select_client,

    # "upsert_cliente_draft_tool": on_upsert_cliente_draft,
    # "upsert_direccion_draft_tool": on_upsert_direccion_draft,
    # "upsert_orden_draft_tool": on_upsert_orden_draft,
 
}
 