# app/graph/tools_pkg/actualizar_refs_tool.py
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from pydantic import BaseModel, Field
from langchain_core.tools import StructuredTool


class ActualizarRefsArgs(BaseModel):
    """Actualiza refs en el estado.

    `changes` debe ser una lista de dicts. Cada elemento puede venir en una de estas formas:
      - {"mi_ref": "valor"}
      - {"ref": "mi_ref", "valor": "valor"}
      - {"ref": "mi_ref", "value": "valor"}
      - {"a": 1, "b": "x"} (se interpretan todas las claves)
    """
    changes: List[Dict[str, Any]] = Field(
        ...,
        description=(
            "Lista de cambios de refs. Formatos admitidos: "
            "[{\"mi_ref\": \"valor\"}, {\"ref\": \"otra\", \"valor\": 123}]. "
            "Se agregan/actualizan las refs con el valor indicado."
        ),
    )
    echo: Optional[Dict[str, Any]] = Field(default=None, description="Eco opcional para debug")
    message_to_user: Optional[str] = Field(
        default=None,
        description="Mensaje opcional para mostrar al usuario tras actualizar refs.",
    )
    refs: Optional[Dict[str, Any]] = Field(default=None, exclude=True)


_RESERVED_KEYS = {"ref", "name", "key", "valor", "value", "val"}


def _normalize_changes(changes: List[Dict[str, Any]]) -> List[Tuple[str, Any]]:
    ops: List[Tuple[str, Any]] = []
    for item in changes or []:
        if not isinstance(item, dict):
            continue

        # Forma explícita {ref: "x", valor: ...}
        if isinstance(item.get("ref") or item.get("name") or item.get("key"), str) and (
            "valor" in item or "value" in item or "val" in item
        ):
            key = str(item.get("ref") or item.get("name") or item.get("key") or "").strip()
            if not key:
                continue
            value = item.get("valor") if "valor" in item else item.get("value") if "value" in item else item.get("val")
            ops.append((key, value))
            continue

        # Forma compacta {"a": 1} o multi {"a": 1, "b": "x"}
        for k, v in item.items():
            if k in _RESERVED_KEYS:
                continue
            key = str(k).strip()
            if not key:
                continue
            ops.append((key, v))

    return ops


class ActualizarRefsToolImpl:
    def __init__(self, ctx: Dict[str, Any]):
        self.ctx = ctx
        self.log = ctx.get("logger")

    def run(
        self,
        changes: List[Dict[str, Any]],
        echo: Optional[Dict[str, Any]] = None,
        message_to_user: Optional[str] = None,
        refs: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        ops = _normalize_changes(changes)
        if not ops:
            return {
                "status": "need_more_data",
                "kind": "refs_update",
                "message": "No se recibieron cambios de refs válidos.",
                "missing": ["changes"],
                "message_to_user": message_to_user or "",
            }

        # "last write wins" preservando el orden de la última aparición
        final: Dict[str, Any] = {}
        order: List[str] = []
        for key, val in ops:
            if key in final:
                try:
                    order.remove(key)
                except Exception:
                    pass
            final[key] = val
            order.append(key)

        set_refs = [{"key": k, "value": final.get(k)} for k in order]

        return {
            "status": "ok",
            "kind": "refs_update",
            "set": set_refs,
            "echo": echo or {},
            "message_to_user": message_to_user or "",
        }


def build_tools(ctx: Dict[str, Any]) -> List[Any]:
    impl = ActualizarRefsToolImpl(ctx)

    tool = StructuredTool.from_function(
        func=impl.run,
        name="actualizar_refs_tool",
        description=(
            "ENTITY=refs. Actualiza refs del estado de la conversación. "
            "Recibe `changes` como lista de dicts donde cada ref se asigna a un valor. "
            "Ejemplo: changes=[{\"main_flow\": \"crear:orden\"}, {\"last_runtime_proc\": \"paso1\"}]."
        ),
        args_schema=ActualizarRefsArgs,
    )

    tool.metadata = {
        "write": True,
        "confirmation": "Runtime",
        "allow": [],
        "policies": [],
        "returns": {"status": "ok|need_more_data", "set": "list"},
        "intent_object": "actualizar:refs",
        "allowed_procedures": ["determinar:procedimiento","actualizar:base"],
        "final_flags": [],
    }

    return [tool]
