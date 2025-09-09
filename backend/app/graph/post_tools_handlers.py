from __future__ import annotations
from typing import  Any
from app.graph.flags import VALID_FLAGS as f
from app.graph.flags import merge_flags
from collections.abc import Callable

def _payload_dict(content):
    if isinstance(content, dict):
        return content
    if isinstance(content, list):
        # algunos providers pasan “parts”; coge el primer dict tal cual
        for part in content:
            if isinstance(part, dict):
                return part
    return None 



# ========== Handlers ==========

def on_update_user(payload: dict[str, Any], flags: list[str], refs: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """
    Envelope esperado (ejemplo):
    {"status":"ok","kind":"user_update","context":{"contact_id":"..."},"updated_fields":[...]}
    """
    status = payload.get("status")
    if status == "ok":
        # El usuario ya tiene datos/contacto -> activamos flag y quitamos el contrario
        flags = merge_flags(flags, [f.USR_HAS_DATA_CONTACT,f.ADDR_NOT_ANY], removed=[f.USR_WITHOUT_DATA_CONTACT])

        # Guarda referencia si viene en la tool
        if cid := payload.get("contact_id"):
            refs["contact_id"] = cid

        # Opcional: qué campos se actualizaron
        refs["user_updated_fields"] = payload.get("updated_fields", [])

    elif status == "error":
        refs["last_error_kind"] = payload.get("kind")
        refs["last_error_code"] = payload.get("error_code") or payload.get("error")
        # Puedes marcar un flag genérico de fallo si lo usas
        # flags = merge_flags(flags, add=[f.TOOL_LAST_FAILED])  # si existe

    return {"flags": flags, "refs": refs}


def on_address_list(payload: dict[str, Any], flags: list[str], refs: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """
    {"status":"ok","kind":"address_list","cliente_ids":[...],"items":[...]}
    """
    print(payload)
    status = payload.get("status")
     
    if status == "ok":
        items = payload.get("items", []) or []
        cliente_ids = payload.get("cliente_ids", []) or []

        # Persistimos último listado
        refs["last_addresses"] = items
        refs["last_cliente_ids"] = cliente_ids

        # Flag: hay direcciones?
        if items:
            print('A PUNTITO DE CAMBIAR')
            flags = merge_flags(flags, [f.ADDR_HAS_ANY])
        else:
            flags = merge_flags(flags, removed=[f.ADDR_NOT_ANY])

    elif status == "error":
        refs["last_error_kind"] = payload.get("kind")
        refs["last_error_code"] = payload.get("error_code") or payload.get("error")
     
    return {"flags": flags, "refs": refs}


def on_address_select(payload: dict[str, Any], flags: list[str], refs: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """
    {"status":"ok","kind":"address_select",
     "selected_address_id":"...","context":{"selected_client_id":"...","selected_address":{...}},"updated_fields":[]}
    """
    
    status = payload.get("status")
    if status == "ok":
        refs["selected_address_id"] = payload.get("selected_address_id")
        refs["selected_cliente_id"] = payload.get("cliente_id")
        refs["selected_address"] = payload.get("direccion")

        flags = merge_flags(
            flags,
            [f.ADDR_HAS_SELECTED,f.ADDR_HAS_ANY],
            removed= [f.ADDR_NOT_ANY,f.ADDR_NOT_SELECTED]
        )

    elif status == "error":
        refs["last_error_kind"] = payload.get("kind")
        refs["last_error_code"] = payload.get("error_code") or payload.get("error")
    
    return {"flags": flags, "refs": refs}


def on_address_create(payload: dict[str, Any], flags: list[str], refs: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """
    {"status":"ok","kind":"address_create",
     "cliente_id":"...","context":{"selected_address_id":"...","selected_address":{...}...},"updated_fields":["created"]}
    """
    status = payload.get("status")
    if status == "ok":
        refs["selected_address_id"] = payload.get("direccion_id")
        refs["selected_cliente_id"] = payload.get("cliente_id")
        refs["selected_address"] = payload.get("direccion")

        # Tras crear una dirección, ya hay direcciones y una “seleccionada”
        flags = merge_flags(
            flags,
            [f.ADDR_HAS_ANY, f.ADDR_HAS_SELECTED],
            removed= [f.ADDR_NOT_ANY,f.ADDR_NOT_SELECTED]
                
        )

    elif status == "error":
        refs["last_error_kind"] = payload.get("kind")
        refs["last_error_code"] = payload.get("error_code") or payload.get("error")
    print(f"FLAGS:{flags}")
    return {"flags": flags, "refs": refs}


def on_address_update(payload: dict[str, Any], flags: list[str], refs: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """
    {"status":"ok","kind":"address_update", "context": {
     "selected_address_id":"...","selected_client_id":"..."},"updated_fields":[...],"direccion":{...}}
    """
    status = payload.get("status")
    if status == "ok":
        refs["selected_address_id"] = payload.get("direccion_id") or refs.get("selected_address_id")
        refs["selected_cliente_id"] = payload.get("cliente_id") or refs.get("selected_cliente_id")
        refs["selected_address"] = payload.get("direccion")
        refs["last_updated_fields"] = payload.get("updated_fields", [])

        flags = merge_flags(flags, 
            [f.ADDR_HAS_ANY,f.ADDR_HAS_SELECTED],
            removed= [f.ADDR_NOT_ANY,f.ADDR_NOT_SELECTED]
        )

        # Si la tool te devuelve un ID distinto de cliente (movida de dirección), ya quedó reflejado arriba.

    elif status == "error":
        refs["last_error_kind"] = payload.get("kind")
        refs["last_error_code"] = payload.get("error_code") or payload.get("error")

    print(f"FLAGS:{flags}")
    return {"flags": flags, "refs": refs}


# ========== Registro de handlers por NOMBRE DE TOOL ==========

POST_TOOL_HANDLERS: dict[str, Callable[[dict[str, Any], list[str], dict[str, Any]], dict[str, dict[str, Any]]]] = {
    # User
    "tool_update_user": on_update_user,  # ← corregido (antes ponías "update_user_tool")

    # Direcciones
    "tool_list_user_addresses": on_address_list,
    "tool_select_address": on_address_select,
    "tool_create_address": on_address_create,
    "tool_update_address": on_address_update,
}
