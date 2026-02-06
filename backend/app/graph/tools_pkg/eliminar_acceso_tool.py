from __future__ import annotations

from typing import Any, Dict, Optional
from uuid import UUID

from langchain_core.tools import StructuredTool
from sqlalchemy.orm import Session

from app.crud.acceso import crud_acceso
from app.models.acceso import EstadoAcceso
from app.graph.tools_schemas.accesos import EliminarAccesoArgs


def _to_uuid(v: Any) -> Optional[UUID]:
    try:
        return UUID(str(v))
    except Exception:
        return None


def _state_str(v: Any) -> str:
    if v is None:
        return ""
    try:
        return str(v.value)
    except Exception:
        return str(v)


class EliminarAccesoToolImpl:
    """
    Implementación para cancelar (no borrar) un acceso existente.
    """

    def __init__(self, ctx: Dict[str, Any]):
        self.ctx = ctx
        self.db: Session = ctx["db"]
        self.empresa_id: UUID = ctx["empresa_id"]
        self.log = ctx.get("logger")

    def _get_selected_access_id(self) -> Optional[str]:
        refs = self.ctx.get("refs") or {}
        sel_ctx = refs.get("selected_ctx") or {}
        if isinstance(sel_ctx, dict):
            for key in ("selected_access_id", "acceso_id", "access_id"):
                val = sel_ctx.get(key)
                if val:
                    return str(val)
        return None

    def _resolve_access_id(self, acceso_id: Optional[str]) -> Optional[str]:
        if acceso_id:
            return acceso_id
        return self._get_selected_access_id()

    def run(
        self,
        acceso_id: Optional[str] = None,
        echo: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        resolved_id = self._resolve_access_id(acceso_id)
        selected_id = self._get_selected_access_id()

        if not resolved_id:
            return {
                "status": "need_more_data",
                "message": (
                    "Falta el identificador del acceso. "
                    "Indica su `acceso_id` para continuar."
                ),
                "missing": ["acceso_id"],
            }

        if resolved_id and selected_id and resolved_id != selected_id:
            return {
                "status": "error",
                "message": (
                    "El `acceso_id` no coincide con el acceso seleccionado. "
                    "Selecciona el acceso correcto e inténtalo de nuevo."
                ),
            }

        aid = _to_uuid(resolved_id) if resolved_id else None
        if not aid:
            return {
                "status": "need_more_data",
                "message": (
                    "Falta el identificador del acceso. "
                    "Indica su `acceso_id` para continuar."
                ),
                "missing": ["acceso_id"],
            }

        acceso = crud_acceso.get(self.db, aid, self.empresa_id)
        if not acceso:
            return {
                "status": "error",
                "message": "El acceso no existe o no pertenece a la empresa.",
            }

        estado_actual = _state_str(getattr(acceso, "estado", None)).lower()
        if estado_actual in {"cancelado", "cancelada", "canceled", "cancelled"}:
            return {
                "status": "already_current",
                "kind": "acceso_cancel",
                "acceso_id": str(acceso.id),
                "estado": estado_actual or "cancelado",
                "message": "El acceso ya estaba cancelado.",
                "echo": echo or {},
            }

        try:
            acceso.estado = EstadoAcceso.cancelado
            self.db.commit()
            self.db.refresh(acceso)
        except Exception as e:
            try:
                self.db.rollback()
            except Exception:
                pass
            return {
                "status": "error",
                "message": f"Fallo al cancelar el acceso: {e}",
            }

        return {
            "status": "ok",
            "kind": "acceso_cancel",
            "acceso_id": str(acceso.id),
            "estado": "cancelado",
            "echo": echo or {},
        }


def build_tools(ctx: Dict[str, Any]):
    impl = EliminarAccesoToolImpl(ctx)

    tool = StructuredTool.from_function(
        func=impl.run,
        name="eliminar_acceso_tool",
        description=(
            "Cancela un acceso existente. No elimina registros; cambia el estado a 'cancelado'. "
            "Entrada mínima: `acceso_id` (UUID); si hay un acceso seleccionado en contexto, debe coincidir."
        ),
        args_schema=EliminarAccesoArgs,
    )

    tool.metadata = {
        "write": True,
        "confirmation": "Runtime",
        "allow": [],
        "policies": [],
        "returns": {
            "status": "ok|already_current|need_more_data|error",
            "acceso_id": "UUID del acceso",
            "estado": "cancelado",
        },
        "intent_object": "eliminar:acceso",
        "allowed_procedures": ["eliminar:acceso", "eliminar:acceso:ejecutar"],
        "final_flags": "",
    }

    return [tool]
