from __future__ import annotations

from typing import Any, Dict, Optional
from uuid import UUID

from pydantic import BaseModel, Field, ConfigDict, model_validator
from langchain_core.tools import StructuredTool
from sqlalchemy.orm import Session

from app.graph.flags import VALID_FLAGS as f
from app.crud.orden_servicio import crud_orden_servicio
from app.crud.servicio_asignado import crud_servicio_asignado
from app.models.orden_servicio import EstadoOrden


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


class EliminarOrdenArgs(BaseModel):
    """
    Cancela una orden existente (no la elimina de la base de datos).
    """

    model_config = ConfigDict(extra="ignore")

    orden_id: Optional[str] = Field(
        default=None,
        description=(
            "UUID de la orden a cancelar. "
            "Si no se aporta, se usa la orden seleccionada en el contexto."
        ),
    )
    echo: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Eco opcional para debug.",
    )

    @model_validator(mode="before")
    @classmethod
    def _normalize_input(cls, values: Any) -> Any:
        if not isinstance(values, dict):
            return values
        data = dict(values)

        if not data.get("orden_id") and data.get("order_id"):
            data["orden_id"] = data.pop("order_id")

        oid = data.get("orden_id")
        if oid is not None:
            s = str(oid).strip()
            if not s or s.lower() in {"<orden_id>", "orden_id", "<order_id>", "order_id"}:
                data["orden_id"] = None
            else:
                data["orden_id"] = s

        return data


class EliminarOrdenToolImpl:
    def __init__(self, ctx: Dict[str, Any]):
        self.ctx = ctx
        self.db: Session = ctx["db"]
        self.empresa_id: UUID = ctx["empresa_id"]
        self.log = ctx.get("logger")

    def _get_selected_order_id(self) -> Optional[str]:
        refs = self.ctx.get("refs") or {}
        sel_ctx = refs.get("selected_ctx") or {}
        if isinstance(sel_ctx, dict):
            for key in ("selected_order_id", "orden_id", "order_id"):
                val = sel_ctx.get(key)
                if val:
                    return str(val)
        return None

    def _resolve_order_id(self, orden_id: Optional[str]) -> Optional[str]:
        if orden_id:
            return orden_id
        return self._get_selected_order_id()

    def run(
        self,
        orden_id: Optional[str] = None,
        echo: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        resolved_id = self._resolve_order_id(orden_id)
        selected_id = self._get_selected_order_id()
        if not resolved_id:
            return {
                "status": "need_more_data",
                "message": (
                    "Falta el identificador de la orden. "
                    "Indica su `orden_id` para continuar."
                ),
                "missing": ["orden_id"],
            }
        if resolved_id and selected_id and resolved_id != selected_id:
            return {
                "status": "error",
                "message": (
                    "El `orden_id` no coincide con la orden seleccionada. "
                    "Selecciona la orden correcta e inténtalo de nuevo."
                ),
            }
        oid = _to_uuid(resolved_id) if resolved_id else None
        if not oid:
            return {
                "status": "need_more_data",
                "message": (
                    "Falta el identificador de la orden. "
                    "Indica su `orden_id` para continuar."
                ),
                "missing": ["orden_id"],
            }

        orden = crud_orden_servicio.get_by_id(
            self.db,
            orden_id=oid,
            empresa_id=self.empresa_id,
        )
        if not orden:
            return {
                "status": "error",
                "message": "La orden no existe o no pertenece a la empresa.",
            }

        estado_actual = _state_str(getattr(orden, "estado", None)).lower()
        if estado_actual in {"cancelada", "cancelado", "canceled", "cancelled"}:
            return {
                "status": "already_current",
                "kind": "orden_cancel",
                "orden_id": str(orden.id),
                "estado": estado_actual or "cancelada",
                "message": "La orden ya estaba cancelada.",
                "echo": echo or {},
            }

        removed_asignaciones = 0
        try:
            asignaciones = crud_servicio_asignado.get_all_by_orden(self.db, orden_id=oid)
            removed_asignaciones = len(asignaciones)
            for asig in asignaciones:
                self.db.delete(asig)

            orden.estado = EstadoOrden.cancelada
            self.db.commit()
            self.db.refresh(orden)
        except Exception as e:
            try:
                self.db.rollback()
            except Exception:
                pass
            return {
                "status": "error",
                "message": f"Fallo al cancelar la orden: {e}",
            }

        return {
            "status": "ok",
            "kind": "orden_cancel",
            "orden_id": str(orden.id),
            "estado": "cancelada",
            "removed_asignaciones": removed_asignaciones,
            "echo": echo or {},
        }


def build_tools(ctx: Dict[str, Any]):
    impl = EliminarOrdenToolImpl(ctx)

    tool = StructuredTool.from_function(
        func=impl.run,
        name="eliminar_orden_tool",
        description=(
            "ENTITY=orden. Cancela una orden existente seleccionada por el usuario. "
            "No elimina registros; cambia el estado a 'cancelada'. "
            "Entrada mínima: `orden_id` (UUID); si hay orden seleccionada, debe coincidir."
        ),
        args_schema=EliminarOrdenArgs,
    )

    tool.metadata = {
        "write": True,
        "confirmation": "Runtime",
        "allow": [
            [f.USR_HAS_DATA_CONTACT, f.ORDER_SELECTED],
        ],
        "policies": [],
        "returns": {
            "status": "ok|already_current|need_more_data|error",
            "orden_id": "UUID de la orden",
            "estado": "cancelada",
        },
        "intent_object": "eliminar:orden",
        "allowed_procedures": ["eliminar:orden", "eliminar:orden:ejecutar"],
        "final_flags": "",
    }

    return [tool]
