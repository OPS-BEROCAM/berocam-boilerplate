from __future__ import annotations
from typing import  Any

def _payload_dict(content: Any) -> dict[str, Any]:
    # Soporta tool que devuelva dict o texto JSON
    if isinstance(content, dict):
        return content
    if isinstance(content, str):
        import json
        try:
            return json.loads(content)
        except Exception:
            return {"status": "raw", "text": content}
    return {"status": "raw", "value": content}

def on_update_user(payload: dict[str, Any], flags: dict[str, Any], refs: dict[str, Any]) -> dict[str, dict[str, Any]]:
    if payload.get("status") == "ok":
        flags["user_data_exist"] = True
        flags["user_require_data_change"] = False
        if cid := payload.get("contact_id"):
            refs["contact_id"] = cid
    # Si la tool pide confirmación, no tocamos flags (el LLM seguirá conversando)
    return {"flags": flags, "refs": refs}

POST_TOOL_HANDLERS = {
    "update_user_tool": on_update_user,
    # "tool_registrar_direccion": on_registrar_direccion,
    # "tool_registrar_servicio": on_registrar_servicio,
}
