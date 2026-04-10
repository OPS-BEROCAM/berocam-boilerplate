# app/graph/tools_pkg/crear_fechahora_tool.py
from __future__ import annotations

from datetime import date, time
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field
from langchain_core.tools import StructuredTool

from app.crud.session_state import crud_session_state


class CrearFechaHoraArgs(BaseModel):
    """Recoge fecha y hora del servicio (validación estricta por esquema)."""

    fecha: date = Field(..., description="Fecha del servicio en formato ISO (YYYY-MM-DD).")
    hora: time = Field(..., description="Hora del servicio en formato ISO (HH:MM[:SS]).")
    refs: Optional[Dict[str, Any]] = Field(default=None, exclude=True)


class CrearFechaHoraToolImpl:
    def __init__(self, ctx: Dict[str, Any]):
        self.ctx = ctx
        self.log = ctx.get("logger")

    @staticmethod
    def _normalize_lang_code(raw: Optional[str]) -> str:
        value = str(raw or "").strip().lower()
        if not value:
            return "es"
        return value.split("-", 1)[0].split("_", 1)[0] or "es"

    def _resolve_language_code(self, refs: Optional[Dict[str, Any]] = None) -> str:
        if isinstance(self.ctx, dict):
            raw_lang = self.ctx.get("lang")
            if isinstance(raw_lang, str) and raw_lang.strip():
                return self._normalize_lang_code(raw_lang)

            ctx_refs = self.ctx.get("refs") or {}
            refs_lang = ctx_refs.get("lang")
            if isinstance(refs_lang, str) and refs_lang.strip():
                return self._normalize_lang_code(refs_lang)

            session_id = self.ctx.get("session_id")
            db = self.ctx.get("db")
            if session_id and db is not None:
                try:
                    snap = crud_session_state.get_state(db, session_id) or {}
                    snap_lang = str(snap.get("lang") or "").strip()
                    if snap_lang:
                        return self._normalize_lang_code(snap_lang)
                except Exception:
                    if self.log:
                        self.log.exception("[crear_fechahora_tool] Error resolving language from session_state")

        if isinstance(refs, dict):
            refs_lang = refs.get("lang")
            if isinstance(refs_lang, str) and refs_lang.strip():
                return self._normalize_lang_code(refs_lang)

        return "es"

    @staticmethod
    def _build_message(lang: str, fecha: date, hora: time) -> str:
        fecha_txt = fecha.isoformat()
        hora_txt = hora.strftime("%H:%M")
        if lang == "en":
            return f"The service date and time have been scheduled for {fecha_txt} at {hora_txt}."
        if lang == "fr":
            return f"La date et l'heure du service ont ete programmees pour le {fecha_txt} a {hora_txt}."
        return f"La fecha y hora del servicio han sido programadas para el {fecha_txt} a las {hora_txt}."

    def run(
        self,
        fecha: date,
        hora: time,
        refs: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        lang = self._resolve_language_code(refs)
        message_to_user = self._build_message(lang, fecha, hora)
        return {
            "status": "ok",
            "kind": "service_date",
            "fecha": fecha.isoformat(),
            "hora": hora.isoformat(),
            "message_to_user": message_to_user,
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
