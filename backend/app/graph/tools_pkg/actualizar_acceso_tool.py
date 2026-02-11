from __future__ import annotations

from typing import Any, Dict, Optional, List
from uuid import UUID
from datetime import datetime

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field, ConfigDict
from sqlalchemy.orm import Session

from app.crud.acceso import crud_acceso
from app.schemas.acceso import AccesoUpdate, EstadoAcceso


# ---------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------

def _to_uuid(v: Any) -> Optional[UUID]:
    try:
        return UUID(str(v))
    except Exception:
        return None


def _parse_dt(s: Optional[str]) -> Optional[datetime]:
    """
    Acepta 'YYYY-MM-DDTHH:MM[:SS]' o con espacio en lugar de 'T'.
    Devuelve datetime naive.
    """
    if not s:
        return None
    txt = str(s).strip()
    if not txt:
        return None
    if "T" not in txt and " " in txt:
        txt = txt.replace(" ", "T", 1)
    try:
        return datetime.fromisoformat(txt)
    except Exception:
        return None


def _enum_estado(s: Optional[str]) -> Optional[EstadoAcceso]:
    if not s:
        return None
    try:
        return EstadoAcceso(s)
    except Exception:
        try:
            return EstadoAcceso(str(s).lower())
        except Exception:
            return None


def _access_to_dict(a) -> Dict[str, Any]:
    estado = getattr(a, "estado", None)
    return {
        "id": str(a.id),
        "acceso_id": str(a.id),
        "access_id": str(a.id),
        "empresa_id": str(getattr(a, "empresa_id", "")) if getattr(a, "empresa_id", None) else None,
        "created_by_id": str(getattr(a, "created_by_id", "")) if getattr(a, "created_by_id", None) else None,
        "managed_by_id": str(getattr(a, "managed_by_id", "")) if getattr(a, "managed_by_id", None) else None,
        "nombre_completo": getattr(a, "nombre_completo", None),
        "email": getattr(a, "email", None),
        "telefono": getattr(a, "telefono", None),
        "numero_documento": getattr(a, "numero_documento", None),
        "enviar_autorizado": getattr(a, "enviar_autorizado", None),
        "matricula_vehiculo": getattr(a, "matricula_vehiculo", None),
        "num_acompanantes": getattr(a, "num_acompanantes", None),
        "margen_entrada": getattr(a, "margen_entrada", None),
        "margen_salida": getattr(a, "margen_salida", None),
        "estado": str(estado.value if hasattr(estado, "value") else estado or ""),
        "direccion_id": str(getattr(a, "direccion_id", "")) if getattr(a, "direccion_id", None) else None,
        "edificio_id": str(getattr(a, "edificio_id", "")) if getattr(a, "edificio_id", None) else None,
        "created_at": getattr(a, "created_at", None).isoformat() if getattr(a, "created_at", None) else None,
        "modified_at": getattr(a, "modified_at", None).isoformat() if getattr(a, "modified_at", None) else None,
        "fecha_hora_entrada": getattr(a, "fecha_hora_entrada", None).isoformat() if getattr(a, "fecha_hora_entrada", None) else None,
        "fecha_hora_salida": getattr(a, "fecha_hora_salida", None).isoformat() if getattr(a, "fecha_hora_salida", None) else None,
    }


# ---------------------------------------------------------------------
# Args schema
# ---------------------------------------------------------------------

class UpdateAccesoArgs(BaseModel):
    """
    Actualiza un acceso existente (datos del autorizado, vigencia, márgenes, etc.).
    """

    model_config = ConfigDict(extra="ignore")

    acceso_id: Optional[str] = Field(
        default=None,
        description="UUID del acceso a actualizar. VIEW=accesses.access_list o selected.selected_access_id.",
    )

    nombre_completo: Optional[str] = Field(default=None, description="Nombre completo del autorizado.")
    email: Optional[str] = Field(default=None, description="Email del autorizado.")
    telefono: Optional[str] = Field(default=None, description="Teléfono del autorizado.")
    numero_documento: Optional[str] = Field(default=None, description="Documento del autorizado.")
    matricula_vehiculo: Optional[str] = Field(default=None, description="Matrícula del vehículo.")
    num_acompanantes: Optional[int] = Field(default=None, description="Número de acompañantes.")
    enviar_autorizado: Optional[bool] = Field(default=None, description="Enviar el acceso al autorizado (email/WhatsApp).")

    fecha_hora_entrada: Optional[str] = Field(default=None, description="Nueva fecha/hora de entrada en ISO (YYYY-MM-DDTHH:MM).")
    fecha_hora_salida: Optional[str] = Field(default=None, description="Nueva fecha/hora de salida en ISO (YYYY-MM-DDTHH:MM).")
    margen_entrada: Optional[int] = Field(default=None, description="Margen de entrada en minutos.")
    margen_salida: Optional[int] = Field(default=None, description="Margen de salida en minutos.")

    direccion_id: Optional[str] = Field(default=None, description="UUID de la dirección asociada (si aplica).")
    edificio_id: Optional[str] = Field(default=None, description="UUID del edificio (si aplica).")
    estado: Optional[str] = Field(default=None, description="Estado del acceso (pendiente, activo, consumido, cancelado, expirado).")

    echo: Optional[Dict[str, Any]] = Field(default=None, description="Eco opcional para debug.")


# ---------------------------------------------------------------------
# Implementación
# ---------------------------------------------------------------------

class UpdateAccesoToolImpl:
    def __init__(self, ctx: Dict[str, Any]):
        self.ctx = ctx
        self.db: Session = ctx["db"]
        self.empresa_id: UUID = ctx["empresa_id"]
        self.log = ctx.get("logger")

    def _resolve_acceso_id(self, acceso_id: Optional[str]) -> Optional[UUID]:
        if acceso_id:
            return _to_uuid(acceso_id)
        sel = (self.ctx.get("refs") or {}).get("selected_ctx") or {}
        for k in ("selected_access_id", "acceso_id", "access_id"):
            if sel.get(k):
                return _to_uuid(sel.get(k))
        return None

    def run(self, **raw_kwargs) -> Dict[str, Any]:
        args = UpdateAccesoArgs(**raw_kwargs)

        aid = self._resolve_acceso_id(args.acceso_id)
        if not aid:
            return {
                "status": "need_more_data",
                "missing": ["acceso_id"],
                "message": "Falta acceso_id (usa el acceso seleccionado o indica uno).",
            }

        acceso = crud_acceso.get(self.db, aid, self.empresa_id)
        if not acceso:
            return {
                "status": "error",
                "message": "El acceso no existe o no pertenece a la empresa.",
            }

        # Construir dict de actualización evitando sobreescribir con None campos obligatorios
        update_data: Dict[str, Any] = {}

        def _set_optional(key: str, val: Any) -> None:
            if val is not None:
                update_data[key] = val

        for key, val in (
            ("nombre_completo", args.nombre_completo),
            ("email", args.email),
            ("telefono", args.telefono),
            ("numero_documento", args.numero_documento),
            ("matricula_vehiculo", args.matricula_vehiculo),
            ("num_acompanantes", args.num_acompanantes),
            ("enviar_autorizado", args.enviar_autorizado),
            ("margen_entrada", args.margen_entrada),
            ("margen_salida", args.margen_salida),
            ("estado", _enum_estado(args.estado)),
        ):
            _set_optional(key, val)

        # direccion_id puede ser nullable en BD; edificio_id NO: solo lo tocamos si llega valor
        dir_uuid = _to_uuid(args.direccion_id)
        if args.direccion_id is not None:
            update_data["direccion_id"] = dir_uuid

        edi_uuid = _to_uuid(args.edificio_id)
        if args.edificio_id is not None:
            if not edi_uuid:
                return {
                    "status": "need_more_data",
                    "missing": ["edificio_id"],
                    "message": "El edificio_id no es un UUID válido.",
                }
            update_data["edificio_id"] = edi_uuid

        # Fechas: solo si vienen; si vienen y no parsean, pedir corrección
        if args.fecha_hora_entrada is not None:
            f_in = _parse_dt(args.fecha_hora_entrada)
            if not f_in:
                return {
                    "status": "need_more_data",
                    "missing": ["fecha_hora_entrada"],
                    "message": "fecha_hora_entrada no tiene formato ISO válido (YYYY-MM-DDTHH:MM).",
                }
            update_data["fecha_hora_entrada"] = f_in

        if args.fecha_hora_salida is not None:
            f_out = _parse_dt(args.fecha_hora_salida)
            if not f_out:
                return {
                    "status": "need_more_data",
                    "missing": ["fecha_hora_salida"],
                    "message": "fecha_hora_salida no tiene formato ISO válido (YYYY-MM-DDTHH:MM).",
                }
            update_data["fecha_hora_salida"] = f_out

        # Si no hay ningún campo para actualizar
        if not update_data:
            return {
                "status": "need_more_data",
                "missing": ["campos_modificar"],
                "message": "No se indicó ningún campo a modificar.",
            }

        update_obj = AccesoUpdate(**update_data)

        try:
            acceso = crud_acceso.update(self.db, acceso, update_obj)
        except Exception as e:
            try:
                self.db.rollback()
            except Exception:
                pass
            return {
                "status": "error",
                "message": f"No se pudo actualizar el acceso: {e}",
            }

        updated_fields = list(update_obj.model_dump(exclude_unset=True).keys())

        return {
            "status": "ok",
            "kind": "acceso_update",
            "acceso_id": str(acceso.id),
            "updated_fields": updated_fields,
            "access": _access_to_dict(acceso),
            "echo": args.echo or {},
        }


def build_tools(ctx: Dict[str, Any]):
    impl = UpdateAccesoToolImpl(ctx)

    tool = StructuredTool.from_function(
        func=impl.run,
        name="actualizar_acceso_tool",
        description="Actualiza un acceso existente (datos del autorizado, fechas, márgenes, contacto, estado). Requiere acceso_id y al menos un campo a modificar.",
        args_schema=UpdateAccesoArgs,
    )

    tool.metadata = {
        "write": True,
        "confirmation": "Runtime",
        "allow": [],
        "policies": [],
        "returns": {"status": "ok|need_more_data|error"},
        "intent_object": "actualizar:acceso",
        "allowed_procedures": ["actualizar:acceso", "actualizar:acceso:ejecutar"],
        "final_flags": [],
    }

    return [tool]
