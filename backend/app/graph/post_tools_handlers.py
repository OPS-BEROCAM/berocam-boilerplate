# app/graph/post_tools_handlers.py
from __future__ import annotations
from typing import Any, Dict, Optional, List

# ================== Helpers comunes ==================

def _as_payload_dict(content: Any) -> Dict[str, Any]:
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

# Alias para compatibilidad con nodos que importan _payload_dict
def _payload_dict(content):
    return _as_payload_dict(content)


def _add_flag(flags: list[str], flag: str) -> None:
    if flag and flag not in flags:
        flags.append(flag)


def _remove_flag(flags: list[str], flag: str) -> None:
    if flag in flags:
        flags.remove(flag)


def _set_ref(refs: Dict[str, Any], key: str, value: Any) -> None:
    if value is not None:
        refs[key] = value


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
    if status == "ok":
        _add_flag(flags, "user_data_exist")
        _remove_flag(flags, "user_require_data_change")
        if cid := payload.get("contact_id"):
            refs["contact_id"] = cid
    _after_status(flags, refs, status)
    return {"flags": flags, "refs": refs}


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
        _remove_flag(flags, "missing_user_contact")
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
    return {"flags": flags, "refs": refs}


def on_upsert_cliente_draft(payload: Dict[str, Any], flags: list[str], refs: Dict[str, Any]):
    status = (payload.get("status") or "").lower()

    if status in {"need_more_data", "require_fields", "error"}:
        _add_flag(flags, "awaiting_user_input")
        _capture_missing(refs, "cliente", payload)
        _after_status(flags, refs, status)
        return {"flags": flags, "refs": refs}

    if status in {"ok", "already_current"} and payload.get("draft_cliente"):
        refs["draft_cliente"] = payload["draft_cliente"]
        _add_flag(flags, "client_available")
        # compat
        _add_flag(flags, "with_user_contact")
        _remove_flag(flags, "without_user_contact")
        _remove_flag(flags, "missing_user_contact")

    _after_status(flags, refs, status)
    return {"flags": flags, "refs": refs}


def on_upsert_direccion_draft(payload: Dict[str, Any], flags: list[str], refs: Dict[str, Any]):
    status = (payload.get("status") or "").lower()

    if status in {"need_more_data", "require_fields", "error"}:
        _capture_missing(refs, "direccion", payload)
        _after_status(flags, refs, status)
        return {"flags": flags, "refs": refs}

    if status in {"ok", "already_current"} and payload.get("draft_direccion"):
        refs["draft_direccion"] = payload["draft_direccion"]
        _add_flag(flags, "address_available")
        # compat
        _remove_flag(flags, "without_address")
        _remove_flag(flags, "missing_address")

    _after_status(flags, refs, status)
    return {"flags": flags, "refs": refs}


def on_upsert_orden_draft(payload: Dict[str, Any], flags: list[str], refs: Dict[str, Any]):
    status = (payload.get("status") or "").lower()

    if status in {"need_more_data", "require_fields", "error"}:
        _capture_missing(refs, "orden", payload)
        _after_status(flags, refs, status)
        return {"flags": flags, "refs": refs}

    if status in {"ok", "already_current"} and payload.get("draft_orden"):
        refs["draft_orden"] = payload["draft_orden"]
        servicios = payload.get("servicios") or []
        if servicios:
            refs["draft_servicios"] = servicios
            _add_flag(flags, "order_available")
            _remove_flag(flags, "without_services")

    _after_status(flags, refs, status)
    return {"flags": flags, "refs": refs}


# ================== Registro de handlers ==================

POST_TOOL_HANDLERS: Dict[str, Any] = {
    "tool_update_user": on_update_user,
    "create_orden_tool": on_create_orden,

    "upsert_cliente_draft_tool": on_upsert_cliente_draft,
    "upsert_direccion_draft_tool": on_upsert_direccion_draft,
    "upsert_orden_draft_tool": on_upsert_orden_draft,
}
