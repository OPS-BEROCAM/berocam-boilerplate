# app/graph/tools_pkg/actualizar_flags_tool.py
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from pydantic import BaseModel, Field
from langchain_core.tools import StructuredTool


class ActualizarFlagsArgs(BaseModel):
    """Actualiza flags en el estado.

    `changes` debe ser una lista de dicts. Cada elemento puede venir en una de estas formas:
      - {"mi_flag": true}
      - {"flag": "mi_flag", "estado": true}
      - {"flag": "mi_flag", "value": true}
      - {"a": true, "b": false} (se interpretan todas las claves)
    """
    changes: List[Dict[str, Any]] = Field(
        ...,
        description=(
            "Lista de cambios de flags. Formatos admitidos: "
            "[{\"mi_flag\": true}, {\"flag\": \"otro\", \"estado\": false}]. "
            "True añade/activa el flag; False lo elimina del estado si existe."
        ),
    )
    echo: Optional[Dict[str, Any]] = Field(default=None, description="Eco opcional para debug")
    message_to_user: Optional[str] = Field(
        default=None,
        description="Mensaje opcional para mostrar al usuario tras actualizar flags.",
    )
    refs: Optional[Dict[str, Any]] = Field(default=None, exclude=True)


def _to_bool(v: Any) -> bool:
    if isinstance(v, bool):
        return v
    if v is None:
        return False
    if isinstance(v, (int, float)):
        return bool(v)
    s = str(v).strip().lower()
    if s in {"true", "t", "1", "yes", "y", "si", "sí", "on"}:
        return True
    if s in {"false", "f", "0", "no", "n", "off"}:
        return False
    return bool(s)


def _normalize_changes(changes: List[Dict[str, Any]]) -> List[Tuple[str, bool]]:
    ops: List[Tuple[str, bool]] = []
    for item in changes or []:
        if not isinstance(item, dict):
            continue

        # Forma explícita {flag: "x", estado: true}
        if isinstance(item.get("flag"), str) and ("estado" in item or "value" in item):
            flag = str(item.get("flag") or "").strip()
            if not flag:
                continue
            estado = _to_bool(item.get("estado") if "estado" in item else item.get("value"))
            ops.append((flag, estado))
            continue

        # Forma compacta {"a": true} o multi {"a": true, "b": false}
        for k, v in item.items():
            if k in {"flag", "estado", "value"}:
                continue
            flag = str(k).strip()
            if not flag:
                continue
            ops.append((flag, _to_bool(v)))

    return ops


class ActualizarFlagsToolImpl:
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
                "kind": "flags_update",
                "message": "No se recibieron cambios de flags válidos.",
                "missing": ["changes"],
                "message_to_user": message_to_user or "",
            }

        # "last write wins" preservando el orden de la última aparición
        final: Dict[str, bool] = {}
        order: List[str] = []
        for flag, val in ops:
            if flag in final:
                try:
                    order.remove(flag)
                except Exception:
                    pass
            final[flag] = bool(val)
            order.append(flag)

        set_flags = [f for f in order if final.get(f) is True]
        removed_flags = [f for f in order if final.get(f) is False]

        return {
            "status": "ok",
            "kind": "flags_update",
            "set": set_flags,
            "removed": removed_flags,
            "echo": echo or {},
            "message_to_user": message_to_user or "",
        }


def build_tools(ctx: Dict[str, Any]) -> List[Any]:
    impl = ActualizarFlagsToolImpl(ctx)

    tool = StructuredTool.from_function(
        func=impl.run,
        name="actualizar_flags_tool",
        description=(
            "ENTITY=flags. Activa o elimina flags del estado de la conversación. "
            "Recibe `changes` como lista de dicts donde cada flag se pone a True/False. "
            "True => añade/activa el flag; False => elimina el flag si existe. "
            "Ejemplo: changes=[{\"nueva_cuenta\": true}, {\"cuenta_existente\": false}]."
        ),
        args_schema=ActualizarFlagsArgs,
    )

    tool.metadata = {
        "write": True,
        "confirmation": "None",
        "allow": [],
        "policies": [],
        "returns": {"status": "ok|need_more_data", "set": "list", "removed": "list"},
        "intent_object": "actualizar:flags",
        "allowed_procedures": ["crear:orden:*"],
        "final_flags": [],
    }

    return [tool]
