# app/graph/flags.py
from __future__ import annotations
from typing import Optional
from uuid import UUID
from sqlalchemy.orm import Session
from app.crud.user import has_valid_contact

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

def merge_flags(
    existing: Optional[list] = None,
    derived: Optional[list] = None,
    overrides: Optional[list] = None,
) -> list:
    """
    Fusión ordenada de flags:
    1) existing (del snapshot)  ← base
    2) derived (desde BD)       ← pisa a existing
    3) overrides (API)          ← pisa a derived
    """
    out = list(existing or [])
    if derived:
        out = list(set(out) | set(derived))
       
    if overrides:
        out = list(set(out) | set (overrides))
   
    return out
