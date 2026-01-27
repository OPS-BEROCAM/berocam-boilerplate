# app/graph/flags.py
from __future__ import annotations
from typing import Optional,Dict, Any, List
from typing import Annotated
from uuid import UUID
from sqlalchemy.orm import Session
from app.crud.user import has_valid_contact
from fastapi.encoders import jsonable_encoder 
from enum import StrEnum

class VALID_FLAGS (StrEnum):
    USR_HAS_DATA_CONTACT = "with_user_contact"
    USR_WITHOUT_DATA_CONTACT = "without_user_contact"
    ADDR_HAS_SELECTED = "address_selected"
    ADDR_NOT_SELECTED = "without_address_selected"
    ADDR_HAS_ANY = "with_address"
    ADDR_NOT_ANY = "without_address"
    ACCOUNT_SELECTED = "account_selected"
    ACCOUNT_NOT_SELECTED = "account_not_selected"
    ORDER_SELECTED = "order_selected"
    ORDER_NOT_SELECTED = "without_order_selected"
    ORDER_HAS_ANY = "with_orders"
    ORDER_NOT_ANY = "without_orders"
    PRINCIPAL_NOT_VALIDATED="principal_not_validated"
    PRINCIPAL_VALIDATED="principal_validated"
    NEEDS_CONFIRMATION="needs_confirmation"
    QUOTE_ACCPETED="confirmed_crear_cotizacion"
    WITHOUT_QUOTATION="non_confirmed_crear_cotizacion"   
    WITH_SERVICE_DATE = "fecha_hora_disponible"
    WITHOUT_SERVICE_DATE="fecha_hora_no_disponible"

# ==== Derivadores desde BD (implementa con tus modelos/servicios) ====

 

def _has_active_address(db: Session, user_id: UUID) -> bool:
    # Marca true si el usuario tiene direcciones asociadas


    return False

# # ==== API pública del módulo (OBSOLETO) ====

# def derive_flags_from_db(db: Session, *, user_id: UUID, session_id: UUID) -> dict[str, bool]:
#     """
#     Calculo de flags “duros” desde la Base de Datos. Se llama SIEMPRE al inicio del turno.
#     """
#     return {
#         "with_user_contact" if has_valid_contact(db, user_id) else "without_user_contact",
#         "with_address" if _has_active_address(db, user_id) else "without_address",
#         # Añadir aquí más flags derivados
#     }



 
def merge_flags(*lists: list[str], removed: list[str] | None = None) -> list[str]:
    """
    Fusiona un número arbitrario de listas de strings en una sola lista,
    eliminando duplicados y preservando el orden de aparición.
    Permite además eliminar etiquetas específicas mediante el parámetro `removed`.
    """
    
    merged: list[str] = []
    seen: set[str] = set()  # para deduplicar en O(1)
    removed_set: set[str] = set(removed or [])  # exclusión rápida en O(1)

    for l in lists:
        for x in l:
            if x not in seen and x not in removed_set:
                merged.append(x)
                seen.add(x)  # marcamos como ya visto
    
    return merged

# ---------- Normalización JSON ----------
def canon(x: Any) -> Any:
    """Convierte a JSON-safe (datetime→ISO, UUID→str, sets/tuplas→listas, etc.)."""
    return jsonable_encoder(x)

# ---------- Flags en el estado ----------
def _ensure_flags(state: Dict) -> None:
    state.setdefault("flags", [])

def has_flag(state: Dict, flag: str) -> bool:
    _ensure_flags(state)
    return flag in set(state["flags"])

def add_flag(state: Dict, flag: str) -> None:
    _ensure_flags(state)
    s = set(state["flags"]); s.add(flag)
    state["flags"] = list(s)

def del_flag(state: Dict, flag: str) -> None:
    _ensure_flags(state)
    s = set(state["flags"]); s.discard(flag)
    state["flags"] = list(s)


 
 
