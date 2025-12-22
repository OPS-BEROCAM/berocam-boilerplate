from __future__ import annotations
from typing import (
    Any,
    Dict,
    Mapping,
    Optional,
    TypedDict,
    Literal,
    cast,
)
from uuid import UUID


# ============================================================
#  PendingInfo Type
# ============================================================

from typing import TypedDict, Optional, Dict, Any, Literal, List
from uuid import UUID
import copy
from datetime import datetime, timezone


class PendingInfo(TypedDict, total=False):
    """
    Estructura tipada que representa el estado 'pendiente' de una interacción
    con el agente conversacional. Este diccionario se almacena normalmente
    dentro de `state["pending_info"]` y sirve para retomar un flujo
    interrumpido (por ejemplo, cuando faltan datos o se está esperando confirmación).

    total=False → significa que los campos son opcionales, no obligatorios en la creación.
    """

    # === ESTADO Y CONTEXTO GENERAL ===

    stage: Literal["collecting", "cancel_asked", "confirm_asked", "cancelled","confirmed", "confirm_acceptance" ]
    """
    Fase actual del flujo de interacción.
      - 'collecting' → el agente está recopilando datos faltantes del usuario.
      - 'cancel_asked' → se ha solicitado cancelar y se espera confirmación final.
      - 'confirm_asked' → se ha solicitado confirmación y se espera respuesta del usuario.
      - 'cancelled' → se ha cancelado
      - 'confirmed' →   se ha confirmado la acción pendiente   
      - 'confirm_acceptance' → se ha solicitado al usuario que confirme aceptación.
    """

    tool: Optional[str]
    """Nombre lógico de la herramienta (tool) que se debe ejecutar o continuar cuando el flujo se reactive."""

    args: Optional[Dict[str, Any]]
    """Diccionario con los argumentos ya recopilados hasta el momento (puede estar incompleto si faltan campos)."""

    why: Optional[str]
    """
    Descripción o metadato funcional que explica la intención del flujo en curso,
    en formato 'INTENT=<...> | OBJECT=<...> | REASON=<...>'.
    Ejemplo: 'INTENT=crear | OBJECT=orden_servicio | REASON=faltan parámetros de dirección'.
    """

    # === DATOS RELACIONADOS CON CAMPOS PENDIENTES ===

    ask_spec: str
    """
    Especificación en texto plano de lo que se debe preguntar al usuario.
    Suele ser una cadena (a veces con saltos de línea) generada por el LLM
    o por `build_ask_spec_from_schema`, con indicaciones sobre los campos
    que faltan y cómo solicitarlos. Ej.: "direccion_id: ¿Cuál es la dirección?"
    """

    summary: Optional[str]
    """
    Texto breve que resume el estado o la operación pendiente.
    Suele generarse automáticamente para mostrar al usuario un resumen antes de confirmar.
    """

    ts: str
    """
    Marca temporal (ISO 8601) que indica cuándo se creó o actualizó por última vez el pending_info.
    Ejemplo: '2025-11-10T08:42:31.450Z'
    """

    # === CAMPOS OPCIONALES ADICIONALES ===

    call_id: Optional[UUID]
    """
    Identificador único de la invocación (útil para rastrear o correlacionar con logs).
    Puede servir para evitar duplicados si el usuario repite una confirmación.
    """

    message: Optional[str]
    """
    Texto opcional con el último mensaje mostrado al usuario o recibido,
    que ayuda a conservar contexto en flujos multivuelta.
    """

    error_count: int
    """
    Contador de errores consecutivos ocurridos durante este flujo pendiente.
    Se usa para decidir si se debe escalar, reintentar o abortar tras varios fallos.
    """


# ============================================================
#  Basic helpers (no mutan el state)
# ============================================================

def get_pending_info(state: Mapping[str, Any]) -> Optional[PendingInfo]:
    """
    Devuelve la pending_info actual del estado, o None si no existe.
    No modifica el state original.
    """
    pi = state.get("pending_info")
    if pi is None:
        return None
    return cast(PendingInfo, pi)


def set_pending_info_delta(pi: PendingInfo) -> Dict[str, Any]:
    """
    Devuelve un delta de estado que establece pending_info al valor indicado.
    Úsalo para iniciar o reemplazar completamente el flujo de una tool.
    """
    return pi


def clear_pending_info_delta() -> Dict[str, Any]:
    """
    Devuelve un delta que borra pending_info (la pone a None).
    """
    return {"pending_info": None}

from fastapi.encoders import jsonable_encoder

def _strip_refs(obj: Any) -> Any:
    """
    Elimina cualquier clave 'refs' de un objeto ya json-safe, recursivamente.
    """
    if isinstance(obj, dict):
        # Quitamos 'refs' y aplicamos recursión al resto
        return {
            k: _strip_refs(v)
            for k, v in obj.items()
            if k != "refs"
        }
    if isinstance(obj, list):
        return [_strip_refs(v) for v in obj]
    if isinstance(obj, tuple):
        return tuple(_strip_refs(v) for v in obj)
    # Otros tipos (str, int, float, None...) se devuelven tal cual
    return obj

def canon(x: Any) -> Any:
    """Normaliza a JSON-safe (datetime→ISO, UUID→str, sets→listas, pydantic→dict...)."""
    endoded = jsonable_encoder(x)  
    return _strip_refs(endoded)

# ============================================================
#  Update helpers (no mutan el state)
# ============================================================
def update_pending_info_delta(
    state: Mapping[str, Any],
    **patch: Any,
) -> Dict[str, Any]:
    current_raw = get_pending_info(state) or {}

    # Copia superficial del dict principal
    current = dict(current_raw)

    # Manejo especial de args
    if "args" in patch:
        raw_args = patch.pop("args")
        if raw_args is None:
            current["args"] = None
        else:
            current["args"] = canon(raw_args)  # JSON-safe + copia profunda

    
    current.update(patch)

    current["ts"] = datetime.now(timezone.utc).isoformat()

    return   cast(PendingInfo, current)

