# app/graph/tools_pkg/crear_fechahora_tool.py
from __future__ import annotations

from datetime import date, time
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field
from langchain_core.tools import StructuredTool


class CrearFechaHoraArgs(BaseModel):
    """Recoge fecha y hora del servicio (validación estricta por esquema)."""

    fecha: date = Field(..., description="Fecha del servicio en formato ISO (YYYY-MM-DD).")
    hora: time = Field(..., description="Hora del servicio en formato ISO (HH:MM[:SS]).")
    refs: Optional[Dict[str, Any]] = Field(default=None, exclude=True)


class CrearFechaHoraToolImpl:
    def __init__(self, ctx: Dict[str, Any]):
        self.ctx = ctx
        self.log = ctx.get("logger")

    def run(
        self,
        fecha: date,
        hora: time,
        refs: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        return {
            "status": "ok",
            "kind": "service_date",
            "fecha": fecha.isoformat(),
            "hora": hora.isoformat(),
        }


def build_tools(ctx: Dict[str, Any]) -> List[Any]:
    impl = CrearFechaHoraToolImpl(ctx)

    tool = StructuredTool.from_function(
        func=impl.run,
        name="crear_fechahora_tool",
        description=(
            "Recoge fecha y hora  seleccionada del servicio. "
            "Debe incluir siempre 'fecha' (YYYY-MM-DD) y 'hora' (HH:MM[:SS])."
            "cuando se completa esta inforción la orden aún no está creada, solo se ha recogido la fecha y hora."
        ),
        args_schema=CrearFechaHoraArgs,
    )

    tool.metadata = {
        "write": True,
        "confirmation": "None",
        "allow": [],
        "policies": [],
        "returns": {"status": "ok", "fecha": "date", "hora": "time"},
        "intent_object": "crear:fechahora",
        "allowed_procedures": ["crear:orden:fechahora"],
        "final_flags": [],
    }

    return [tool]
