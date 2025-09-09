# app/graph/flags.py
from __future__ import annotations
from typing import Optional
from uuid import UUID
from sqlalchemy.orm import Session
from app.crud.user import has_valid_contact

class VALID_FLAGS (enumerate):
    USR_HAS_DATA_CONTACT = "with_user_contact"
    USR_WITHOUT_DATA_CONTACT = "without_user_contact"
    ADDR_HAS_SELECTED = "ADDR_HAS_SELECTED"
    ADDR_NOT_SELECTED = "without_address"
    ADDR_HAS_ANY = "ADDR_HAS_ANY"
    ADDR_NOT_ANY = "ADDR_NOT_ANY"


# ==== Derivadores desde BD (implementa con tus modelos/servicios) ====

 

def _has_active_address(db: Session, user_id: UUID) -> bool:
    # TODO: pon tu lógica real si tienes direcciones
    return False

# ==== API pública del módulo ====

def derive_flags_from_db(db: Session, *, user_id: UUID, session_id: UUID) -> dict[str, bool]:
    """
    Calculo de flags “duros” desde la Base de Datos. Se llama SIEMPRE al inicio del turno.
    """
    return {
        "with_user_contact" if has_valid_contact(db, user_id) else "withouth_user_contact",
        "has_address" if _has_active_address(db, user_id) else "without_address",
        # Añadir aquí más flags derivados
    }

 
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

 
 


