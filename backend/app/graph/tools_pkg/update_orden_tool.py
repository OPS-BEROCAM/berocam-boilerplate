# app/graph/tools_pkg/update_orden_tool.py
from __future__ import annotations

from typing import Any, Dict, List, Optional, Union
from datetime import date, time, datetime

from pydantic import BaseModel, Field
from langchain_core.tools import StructuredTool


# =============================================================================
# Helpers locales (ANTES estaban en orden_upsert_tool; ahora viven aquí)
# =============================================================================

def _as_dict(v: Any) -> Dict[str, Any]:
    return v if isinstance(v, dict) else {}

def _coerce_amount(v: Any) -> Optional[float]:
    if v is None:
        return None
    try:
        return float(v)
    except Exception:
        return None

def _coerce_date(v: Any) -> Optional[str]:
    """
    Devuelve fecha en ISO (YYYY-MM-DD) o None si no puede convertir.
    """
    if not v:
        return None
    if isinstance(v, date) and not isinstance(v, datetime):
        return v.isoformat()
    if isinstance(v, datetime):
        return v.date().isoformat()
    s = str(v).strip()
    try:
        return date.fromisoformat(s).isoformat()
    except Exception:
        # intenta YYYY/MM/DD o DD-MM-YYYY básico
        for fmt in ("%Y/%m/%d", "%d-%m-%Y", "%d/%m/%Y"):
            try:
                return datetime.strptime(s, fmt).date().isoformat()
            except Exception:
                pass
    return None

def _coerce_time(v: Any) -> Optional[str]:
    """
    Devuelve hora HH:MM (24h) o None si no puede convertir.
    """
    if not v:
        return None
    if isinstance(v, time):
        return v.strftime("%H:%M")
    if isinstance(v, datetime):
        return v.strftime("%H:%M")
    s = str(v).strip()
    # Acepta HH:MM, HH:MM:SS
    try:
        return datetime.strptime(s, "%H:%M").strftime("%H:%M")
    except Exception:
        pass
    try:
        return datetime.strptime(s, "%H:%M:%S").strftime("%H:%M")
    except Exception:
        pass
    return None

def _resolve_zona_id(raw: Any) -> Optional[str]:
    """
    Normaliza una zona a un id (placeholder). Adapta a tu lógica real (por etiqueta/slug/uuid).
    """
    if not raw:
        return None
    return str(raw)

def _resolve_servicios_to_detalles(servicios: Any) -> List[Dict[str, Any]]:
    """
    Normaliza 'servicios' (list|dict|str) a 'detalles' con forma:
      [{"nombre": str, "cantidad"?: num, "precio"?: num, "m2"?: num, "extras"?: Any}, ...]
    """
    if servicios is None:
        return []
    # Un dict simple => lista unitaria
    if isinstance(servicios, dict):
        servicios = [servicios]

    detalles: List[Dict[str, Any]] = []
    if isinstance(servicios, list):
        for s in servicios:
            if not isinstance(s, dict):
                detalles.append({"nombre": str(s)})
                continue
            d = {
                "nombre": s.get("nombre") or s.get("servicio") or str(s.get("id") or ""),
            }
            if "cantidad" in s:
                try:
                    d["cantidad"] = float(s["cantidad"])
                except Exception:
                    d["cantidad"] = s["cantidad"]
            if "precio" in s:
                d["precio"] = _coerce_amount(s["precio"])
            if "m2" in s:
                try:
                    d["m2"] = float(s["m2"])
                except Exception:
                    d["m2"] = s["m2"]
            if "extras" in s:
                d["extras"] = s["extras"]
            detalles.append(d)
        return detalles

    # Cualquier otro tipo simple (str/num)
    return [{"nombre": str(servicios)}]


# =============================================================================
# Args schema
# =============================================================================

class UpdateOrdenArgs(BaseModel):
    """
    Argumentos para actualizar/editar una orden existente.
    NOTA: Este tool NO crea órdenes nuevas; para crear usa 'orden_upsert_tool'.
    """
    orden_id: str = Field(..., description="Identificador de la orden a actualizar")

    # Cambios simples
    cliente: Optional[str] = Field(None, description="Id del cliente (si se reasigna)")
    direccion: Optional[str] = Field(None, description="Id de la dirección (si se reasigna)")
    estado: Optional[str] = Field(None, description="Nuevo estado de la orden")
    notas: Optional[str] = Field(None, description="Notas de la orden")

    # Fechahora
    fecha: Optional[Union[str, date, datetime]] = Field(None, description="Fecha del servicio")
    hora: Optional[Union[str, time, datetime]] = Field(None, description="Hora del servicio")

    # Servicios (se normalizan a 'detalles')
    servicios: Optional[Union[List[Any], Dict[str, Any], str]] = Field(
        None, description="Servicios a aplicar. Se normalizan a 'detalles'"
    )

    # Zona, importes
    zona: Optional[Any] = Field(None, description="Zona o id de zona")
    total: Optional[Union[int, float, str]] = Field(None, description="Importe total de la orden")
    # Campo libre por si quieres eco para el post-processing
    echo: Optional[Dict[str, Any]] = Field(None, description="Objeto para eco/debug")


# =============================================================================
# Implementación principal del tool
# =============================================================================

def _update_orden_impl(
    orden_id: str,
    cliente: Optional[str] = None,
    direccion: Optional[str] = None,
    estado: Optional[str] = None,
    notas: Optional[str] = None,
    fecha: Optional[Union[str, date, datetime]] = None,
    hora: Optional[Union[str, time, datetime]] = None,
    servicios: Optional[Union[List[Any], Dict[str, Any], str]] = None,
    zona: Optional[Any] = None,
    total: Optional[Union[int, float, str]] = None,
    echo: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Esta función debería aplicar las actualizaciones en tu capa de servicio/DB.
    Aquí devolvemos un payload estándar y dejamos el “persist” a tu backend real.
    """

    updated_fields: List[str] = []
    out: Dict[str, Any] = {
        "status": "ok",
        "kind": "update_orden",
        "orden_id": orden_id,
        "updated_fields": updated_fields,
        "echo": echo or {},
    }

    # Normalizaciones
    fecha_iso = _coerce_date(fecha) if fecha is not None else None
    hora_hhmm = _coerce_time(hora) if hora is not None else None
    total_num = _coerce_amount(total) if total is not None else None
    zona_id = _resolve_zona_id(zona) if zona is not None else None
    detalles = _resolve_servicios_to_detalles(servicios) if servicios is not None else None

    # Construye un "patch" con los campos presentes
    patch: Dict[str, Any] = {}
    if cliente is not None:
        patch["cliente_id"] = str(cliente)
        updated_fields.append("cliente_id")
    if direccion is not None:
        patch["direccion_id"] = str(direccion)
        updated_fields.append("direccion_id")
    if estado is not None:
        patch["estado"] = str(estado)
        updated_fields.append("estado")
    if notas is not None:
        patch["notas"] = str(notas)
        updated_fields.append("notas")
    if fecha_iso is not None:
        patch["fecha"] = fecha_iso
        updated_fields.append("fecha")
    if hora_hhmm is not None:
        patch["hora"] = hora_hhmm
        updated_fields.append("hora")
    if total_num is not None:
        patch["total"] = total_num
        updated_fields.append("total")
    if zona_id is not None:
        patch["zona_id"] = zona_id
        updated_fields.append("zona_id")
    if detalles is not None:
        patch["detalles"] = detalles
        updated_fields.append("detalles")

    out["patch"] = patch

    # Si no hay nada que actualizar, lo marcamos como already_current (sin error)
    if not updated_fields:
        out["status"] = "already_current"
        out["message"] = "No se proporcionaron campos a actualizar."
        return out

    # >>> Aquí iría tu llamada real al servicio/DB <<<
    # p.ej.: servicio_ordenes.update(orden_id, patch)

    # Devolvemos un contexto ligero para debug/consumo aguas abajo
    out["orden_ctx"] = {
        "orden_id": orden_id,
        "aplicado": True,   # placeholder
        "patch_size": len(updated_fields),
    }
    return out


# =============================================================================
# Creación del StructuredTool + metadata y builder
# =============================================================================

UPDATE_ORDEN_TOOL = StructuredTool.from_function(
    func=_update_orden_impl,
    name="update_orden_tool",
    description=(
        "Actualiza una orden existente (no crea). "
        "Acepta cambios en cliente/dirección/fecha/hora/servicios (detalles)/zona/total/estado/notas. "
        "Requiere 'orden_id'."
    ),
    args_schema=UpdateOrdenArgs,
)

# Metadata usada por tu grafo (policies, dedupe, etc.)
# Nota: dejamos sin policies para no bloquear por flags.
UPDATE_ORDEN_TOOL.metadata = {
    "write": True,
    "policies": [],
    "allow": ["selected_order"],  
    # e.g. [["orden_creada"]] si quisieras exigir flags
    # "dedupe": {"enabled": True, "strategy": "default"}  # activa si te interesa
}

def build_tools(*_args, **_kwargs) -> List[Any]:
    """
    Punto de entrada esperado por tu loader (make_tools.py).
    Devuelve la lista de tools que expone este módulo.
    """
    return [UPDATE_ORDEN_TOOL]
