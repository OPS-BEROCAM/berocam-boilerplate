from __future__ import annotations

from typing import Any, Dict, List, Optional, Iterable
from uuid import UUID

from pydantic import BaseModel, Field
from langchain_core.tools import StructuredTool


# =============================================================================
# Helpers
# =============================================================================

def _to_str_uuid(v: Any) -> Optional[str]:
    """Devuelve el UUID en str si es válido; si no, intenta str(v) si no está vacío."""
    if v is None:
        return None
    try:
        return str(UUID(str(v)))
    except Exception:
        s = str(v).strip()
        return s if s else None


def _extract_access_list(ctx: Dict[str, Any]) -> Optional[List[str]]:
    """
    Intenta extraer una lista de access_ids desde varias rutas posibles:
    - ctx["llm_ctx"]["refs"]["access_ctx"]["access_list"]
    - ctx["llm_ctx"]["refs"]["accesses_ctx"]["accesses"]
    - ctx["llm_ctx"]["refs"]["accesses_ctx"]["access_list"]
    - ctx["llm_ctx"]["access_ctx"]["access_list"]
    - ctx["llm_ctx"]["accesses_ctx"]["accesses"]
    - ctx["llm_ctx"]["accesses_ctx"]["access_list"]
    - ctx["refs"]["access_ctx"]["access_list"]
    - ctx["refs"]["accesses_ctx"]["accesses"]
    - ctx["refs"]["accesses_ctx"]["access_list"]
    - ctx["access_ctx"]["access_list"]
    - ctx["accesses_ctx"]["accesses"]
    - ctx["accesses_ctx"]["access_list"]

    La lista puede venir como:
      - List[str | UUID]
      - List[dict] con claves como "id" | "acceso_id" | "access_id"
    Devuelve una lista de strings (UUID normalizados) o None si no existe.
    """
    candidates = [
        ctx.get("llm_ctx", {}).get("refs", {}) if isinstance(ctx.get("llm_ctx", {}), dict) else {},
        ctx.get("llm_ctx", {}) if isinstance(ctx.get("llm_ctx", {}), dict) else {},
        ctx.get("refs", {}) if isinstance(ctx.get("refs", {}), dict) else {},
        ctx,
    ]

    access_list: Optional[Iterable[Any]] = None
    for base in candidates:
        if not isinstance(base, dict):
            continue
        if "access_list" in base:
            access_list = base.get("access_list")
            if access_list is not None:
                break
        for ctx_key, list_key in (
            ("access_ctx", "access_list"),
            ("accesses_ctx", "accesses"),
            ("accesses_ctx", "access_list"),
        ):
            sub = base.get(ctx_key)
            if isinstance(sub, dict) and list_key in sub:
                access_list = sub.get(list_key)
                if access_list is not None:
                    break
        if access_list is not None:
            break

    if access_list is None:
        return None

    out: List[str] = []
    for item in (access_list or []):
        if isinstance(item, (str, UUID)):
            sid = _to_str_uuid(item)
            if sid:
                out.append(sid)
            continue
        if isinstance(item, dict):
            for k in ("acceso_id", "access_id", "id"):
                if k in item:
                    sid = _to_str_uuid(item[k])
                    if sid:
                        out.append(sid)
                    break
    return out


# =============================================================================
# Args schema
# =============================================================================

class AccessSelectArgs(BaseModel):
    """
    Selecciona un acceso existente (solo en contexto; no toca BD).
    """

    acceso_id: str = Field(..., description="Identificador del acceso a seleccionar (UUID)")
    echo: Optional[Dict[str, Any]] = Field(None, description="Objeto opcional de eco/debug")


# =============================================================================
# Implementación
# =============================================================================

class AccessSelectToolImpl:
    """
    - Verifica que el acceso_id recibido está en la lista disponible en el contexto.
    - No accede a BD.
    """

    def __init__(self, ctx: Dict[str, Any]):
        self.ctx = ctx
        self.log = ctx.get("logger")

    def run(self, acceso_id: str, echo: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        allowed = _extract_access_list(self.ctx)
        if not allowed:
            return {
                "status": "error",
                "kind": "access_select",
                "error_code": "acceso_id_missing",
                "error": "Falta acceso_id en el contexto",
            }

        aid = _to_str_uuid(acceso_id)
        if not aid or aid not in set(allowed):
            return {
                "status": "error",
                "kind": "access_select",
                "error_code": "acceso_id_not_allowed",
                "error": "El acceso_id no está disponible en la lista del contexto",
            }

        return {
            "status": "ok",
            "kind": "access_select",
            "message_to_user": "Acceso seleccionado correctamente.",
            "selected_ctx": {
                "selected_access_id": aid,
            },
            "echo": echo or {},
        }


# =============================================================================
# Builder
# =============================================================================

def build_tools(ctx: Dict[str, Any]):
    """
    Devuelve la tool 'seleccionar_acceso_tool' (READ-only, sin confirmación).
    """
    impl = AccessSelectToolImpl(ctx)

    tool = StructuredTool.from_function(
        func=impl.run,
        name="seleccionar_acceso_tool",
        description=(
            "ENTITY=acceso. Selecciona un acceso existente a partir de su 'acceso_id'. "
            "Debes obtener el id de la lista llm_ctx.views.accesses.accesses (o access_list), "
            "que contiene los accesos disponibles para el usuario. "
            "Esta tool no crea ni modifica accesos; solo identifica cuál de los accesos existentes "
            "se está utilizando para cambios, cancelaciones o consultas."
        ),
        args_schema=AccessSelectArgs,
    )

    tool.metadata = {
        "write": True,
        "confirmation": "None",
        "allow": [],  # no bloquear por contacto/dirección
        "policies": [],  # sin políticas adicionales
        "returns": {"status": "ok|error"},
        "intent_object": "seleccionar:acceso",
        "allowed_procedures": [
            "seleccionar:acceso",
            "eliminar:acceso",
            "eliminar:acceso:seleccionar",
            "actualizar:acceso",
            "actualizar:acceso:seleccionar",
        ],
        "final_flags": "",
    }
    return [tool]
