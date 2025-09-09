# app/crud/session_state_crud.py
from __future__ import annotations

import json
 
from datetime import datetime, UTC  
from typing import Optional, Dict, Any, Tuple, Type
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.session_state import SessionState  # tu modelo SQLAlchemy 2.x (mapeo moderno)
from app.schemas.session_state import SessionStateCreate, SessionStateUpdate


class SessionStateCRUD:
    """
    CRUD para snapshots de estado de LangGraph.

    Notas:
    - Guarda el estado como JSON (str) en la columna `state_json`.
    - Mantiene un historial *corto* en el snapshot (limita `messages`) para que no crezca sin control.
    - La tabla `mensajes` sigue siendo la fuente del historial completo (UI/reporting).
    - Incluye métodos opcionales para concurrencia optimista con `row_ver` (SQL Server).
    """

    def __init__(self, model: Type[SessionState] = SessionState, max_messages: int = 20) -> None:
        """
        :param model: Clase de modelo SQLAlchemy (por defecto, SessionState).
                      En tests puedes inyectar un modelo “testing” compatible.
        :param max_messages: Máximo de mensajes a conservar en el snapshot.
        """
        self.model = model
        self.max_messages = max_messages

    # ---------- helpers ----------

    @staticmethod
    def _to_state_json(state_dict: Dict[str, Any]) -> str:
        """dict -> JSON (str)."""
        return json.dumps(state_dict, ensure_ascii=False)

    @staticmethod
    def _from_state_json(state_json: str) -> Dict[str, Any]:
        """JSON (str) -> dict."""
        return json.loads(state_json) if state_json else {}

    def _trim_messages(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """
        Limita el tamaño de `messages` en el snapshot.
        El historial completo vive en tu tabla `mensajes`.
        """
        #if not isinstance(state, dict):
        #    return state
        #msgs = state.get("messages")
        #if isinstance(msgs, list) and len(msgs) > self.max_messages:
        #    state = {**state, "messages": msgs[-self.max_messages:]}
        return state

    # ---------- operaciones CRUD ----------

    def get_state(self, db: Session, session_id: UUID) -> Optional[Dict[str, Any]]:
        """
        Obtiene el snapshot de estado como dict, o None si no existe.
        """
        row = db.execute(
            select(self.model).where(self.model.session_id == session_id)
        ).scalar_one_or_none()
        if not row:
            return None
        return self._from_state_json(row.state_json)

    def upsert_state(self, db: Session, data: SessionStateCreate) -> None:
        """
        Crea o actualiza (upsert) el snapshot completo de una sesión.

        Comportamiento:
        - Inserta si no existe.
        - Si existe: reemplaza `state_json` y actualiza metadatos (empresa_id, user_id, canal, lang) si vienen informados.
        - Recorta `messages` para mantener pequeño el snapshot.
        """
        state = self._trim_messages(dict(data.state))

        row = db.execute(
            select(self.model).where(self.model.session_id == data.session_id)
        ).scalar_one_or_none()

        
        if row:
            row.state_json = self._to_state_json(state)
            # Metadatos útiles para filtrar/depurar
            row.empresa_id = data.empresa_id or row.empresa_id
            row.user_id = data.user_id or row.user_id
            row.canal = data.canal or row.canal
            row.lang = data.lang or row.lang
            row.updated_at = datetime.now(UTC)
        else:
            row = self.model(
                session_id=data.session_id,
                empresa_id=data.empresa_id,
                user_id=data.user_id,
                canal=data.canal,
                lang=data.lang or "es",
                state_json=self._to_state_json(state),
                created_at=datetime.now(UTC),
                updated_at=datetime.now(UTC),
            )
            db.add(row)

        db.commit()

    def update_state(self, db: Session, session_id: UUID, patch: SessionStateUpdate) -> None:
        """
        Reemplaza por completo el snapshot de una sesión (no hace merge).
        Úsalo cuando ya hayas aplicado tu lógica de reducers en memoria.
        """
        new_state = self._trim_messages(dict(patch.state))

        row = db.execute(
            select(self.model).where(self.model.session_id == session_id)
        ).scalar_one_or_none()

        if row:
            row.state_json = self._to_state_json(new_state)
            row.updated_at = datetime.now(UTC)
        else:
            row = self.model(
                session_id=session_id,
                state_json=self._to_state_json(new_state),
                created_at=datetime.now(UTC),
                updated_at=datetime.now(UTC),
            )
            db.add(row)

        db.commit()

    def delete_state(self, db: Session, session_id: UUID) -> bool:
        """
        Elimina el snapshot. Devuelve True si existía.
        (No borra la tabla `mensajes`: solo el snapshot de `sesiones`).
        """
        row = db.execute(
            select(self.model).where(self.model.session_id == session_id)
        ).scalar_one_or_none()

        if not row:
            return False

        db.delete(row)
        db.commit()
        return True

    # ---------- concurrencia optimista (opcional) ----------

    def get_state_with_rowver(self, db: Session, session_id: UUID) -> Optional[Tuple[Dict[str, Any], bytes]]:
        """
        Devuelve (state_dict, row_ver) para control de concurrencia optimista con SQL Server.

        Requiere que el modelo tenga columna `row_ver` (ROWVERSION). Si no la tiene, lanza NotImplementedError.
        """
        if not hasattr(self.model, "row_ver"):
            raise NotImplementedError("El modelo no define 'row_ver' (ROWVERSION).")

        row = db.execute(
            select(self.model).where(self.model.session_id == session_id)
        ).scalar_one_or_none()
        if not row:
            return None
        return self._from_state_json(row.state_json), row.row_ver  # type: ignore[attr-defined]

    def save_state_if_rowver_matches(
        self,
        db: Session,
        session_id: UUID,
        state: Dict[str, Any],
        expected_rowver: bytes,
    ) -> bool:
        """
        Guarda el snapshot solo si coincide la rowversion leída previamente.
        Devuelve True si guardó; False si hubo conflicto (otro writer actualizó antes).

        Requiere `row_ver` en el modelo.
        """
        if not hasattr(self.model, "row_ver"):
            raise NotImplementedError("El modelo no define 'row_ver' (ROWVERSION).")

        new_state = self._trim_messages(dict(state))

        row = db.execute(
            select(self.model).where(self.model.session_id == session_id)
        ).scalar_one_or_none()

        if not row:
            # No existía: creamos registro
            row = self.model(
                session_id=session_id,
                state_json=self._to_state_json(new_state),
                created_at=datetime.now(UTC),
                updated_at=datetime.now(UTC),
            )
            db.add(row)
            db.commit()
            return True

        # Comparación de rowversion
        if getattr(row, "row_ver") != expected_rowver:
            db.rollback()
            return False

        row.state_json = self._to_state_json(new_state)
        row.updated_at = datetime.now(UTC)
        db.commit()
        return True

crud_session_state = SessionStateCRUD()