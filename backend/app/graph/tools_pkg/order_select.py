# app/tools/order_select_tool.py
from __future__ import annotations

from typing import Any, Dict, List, Optional, Iterable
from uuid import UUID

from pydantic import BaseModel, Field
from langchain_core.tools import StructuredTool

from app.graph.flags import VALID_FLAGS as f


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

def _extract_order_list(ctx: Dict[str, Any]) -> Optional[List[str]]:
    """
    Intenta extraer una lista de order_ids desde varias rutas posibles:
    - ctx["llm_ctx"]["refs"]["order_ctx"]["order_list"]
    - ctx["llm_ctx"]["refs"]["orders_ctx"]["orders"]
    - ctx["llm_ctx"]["refs"]["orders_ctx"]["orders_list"]
    - ctx["llm_ctx"]["order_ctx"]["order_list"]
    - ctx["llm_ctx"]["orders_ctx"]["orders"]
    - ctx["llm_ctx"]["orders_ctx"]["orders_list"]
    - ctx["refs"]["order_ctx"]["order_list"]
    - ctx["refs"]["orders_ctx"]["orders"]
    - ctx["refs"]["orders_ctx"]["orders_list"]
    - ctx["order_ctx"]["order_list"]
    - ctx["orders_ctx"]["orders"]
    - ctx["orders_ctx"]["orders_list"]

    La lista puede venir como:
      - List[str | UUID]
      - List[dict] con claves como "id" | "orden_id" | "order_id"
    Devuelve una lista de strings (UUID normalizados) o None si no existe.
    """
    candidates = [
        ctx.get("llm_ctx", {}).get("refs", {}) if isinstance(ctx.get("llm_ctx", {}), dict) else {},
        ctx.get("llm_ctx", {}) if isinstance(ctx.get("llm_ctx", {}), dict) else {},
        ctx.get("refs", {}) if isinstance(ctx.get("refs", {}), dict) else {},
        ctx,
    ]

    order_list: Optional[Iterable[Any]] = None
    for base in candidates:
        if not isinstance(base, dict):
            continue
        if "order_list" in base:
            order_list = base.get("order_list")
            if order_list is not None:
                break
        for ctx_key, list_key in (
            ("order_ctx", "order_list"),
            ("orders_ctx", "orders"),
            ("orders_ctx", "orders_list"),
        ):
            sub = base.get(ctx_key)
            if isinstance(sub, dict) and list_key in sub:
                order_list = sub.get(list_key)
                if order_list is not None:
                    break
        if order_list is not None:
            break

    if order_list is None:
        return None

    # Normaliza a lista de strings
    out: List[str] = []
    for item in (order_list or []):
        if isinstance(item, (str, UUID)):
            sid = _to_str_uuid(item)
            if sid:
                out.append(sid)
            continue
        if isinstance(item, dict):
            # claves comunes posibles
            for k in ("order_id", "orden_id", "id"):
                if k in item:
                    sid = _to_str_uuid(item[k])
                    if sid:
                        out.append(sid)
                    break
    return out


# =============================================================================
# Args schema
# =============================================================================

class OrderSelectArgs(BaseModel):
    """
    Selecciona una orden existente (SOLO en contexto; no toca BD).
    """
    order_id: str = Field(..., description="Identificador de la orden a seleccionar (UUID)")
    echo: Optional[Dict[str, Any]] = Field(None, description="Objeto opcional de eco/debug")


# =============================================================================
# Implementación
# =============================================================================

class OrderSelectToolImpl:
    """
    - Verifica que el order_id recibido está en la lista de órdenes modificables
      disponible en el contexto (refs -> order_ctx -> order_list).
    - No accede a BD.
    - Payloads:
        OK:
          {
            "status": "ok",
            "kind": "order_select",
            "order_ctx": { "selected_order_id": "<uuid>" }
          }

        ERROR (sin lista de órdenes en el contexto):
          {
            "status": "error",
            "kind": "order_select",
            "error_code": "order_id_missing",
            "error": "Falta order_id en el contexto"
          }

        ERROR (id no permitido/no está en la lista):
          {
            "status": "error",
            "kind": "order_select",
            "error_code": "order_id_not_allowed",
            "error": "El order_id no está disponible en la lista del contexto"
          }
    """
    def __init__(self, ctx: Dict[str, Any]):
        self.ctx = ctx
        self.log = ctx.get("logger")

    def run(self, order_id: str, echo: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        allowed = _extract_order_list(self.ctx)
        if not allowed:
            return {
                "status": "error",
                "kind": "order_select",
                "error_code": "order_id_missing",
                "error": "Falta order_id en el contexto",
            }

        oid = _to_str_uuid(order_id)
        if not oid or oid not in set(allowed):
            return {
                "status": "error",
                "kind": "order_select",
                "error_code": "order_id_not_allowed",
                "error": "El order_id no está disponible en la lista del contexto",
            }

        return {
            "status": "ok",
            "kind": "order_select",
            "selected_ctx": {
                "selected_order_id": oid,
            },
            "echo": echo or {},
        }


# =============================================================================
# Builder
# =============================================================================

def build_tools(ctx: Dict[str, Any]):
    """
    Devuelve la tool 'order_select_tool' (READ-only, sin confirmación).
    """
    impl = OrderSelectToolImpl(ctx)

    tool = StructuredTool.from_function(
        func=impl.run,
        name="seleccionar_orden_tool",
        description=(
            "ENTITY=orden. Selecciona una orden existente a partir de su 'order_id'. "
            "Debes obtener el id de la lista llm_ctx.views.orders.orders (o orders_list), que contiene "
            "las órdenes disponibles para el usuario. "
            "Esta tool no crea ni modifica órdenes; solo identifica cuál de las órdenes existentes "
            "se está utilizando para cambios, cancelaciones o consultas."
        ),
        args_schema=OrderSelectArgs,
    )

    tool.metadata = {
        "write": True,
        "confirmation": "Runtime",
        "allow": [ [f.USR_HAS_DATA_CONTACT,f.ORDER_HAS_ANY]],
        "policies": [],
        "returns": {"status": "ok|error"},
        "intent_object": "seleccionar:orden",
        "allowed_procedures": [
            "seleccionar:orden",
            "eliminar:orden",
            "eliminar:orden:seleccionar",
            "eliminar:orden:*",
            "actualizar:orden",
            "actualizar:orden:seleccionar",
        ],
        "final_flags":f.ORDER_SELECTED


    }
    return [tool]
