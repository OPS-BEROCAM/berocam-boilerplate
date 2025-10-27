# app/crud/tool_execution.py
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, Tuple
from datetime import datetime, timezone, timedelta
from fastapi.encoders import jsonable_encoder  # <—

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.tool_execution import ToolExecution
from fastapi.encoders import jsonable_encoder  # <—


class ToolExecutionCRUD:
    """
    CRUD para 'tool_executions' sin lógica de normalización ni estrategias.
    - La capa de grafo calcula el 'fingerprint' (utils/dedup + safe_tools_node) y lo pasa aquí.
    - Este CRUD se limita a:
        * idempotencia por (session_id, tool_call_id) => reserve_or_get()
        * finalización de una ejecución => finish()
        * consulta de duplicados semánticos por fingerprint => already_done()
        * registro de éxito (útil para dedupe futuro o sintéticos) => record_success()
        * utilidades de lectura => get_last_by_fingerprint(), try_parse_result()
    """

    # ---------------------------------------------------------------------
    # Idempotencia "física" por (session_id, tool_call_id)
    # ---------------------------------------------------------------------
    def reserve_or_get(
        self,
        db: Session,
        *,
        session_id: str,
        tool_call_id: str,
        tool_name: str,
    ) -> Tuple[ToolExecution, bool]:
        """
        Crea una fila en 'running' si no existía. Devuelve (rec, is_new).

        Contrato de unicidad:
        - Índice único en (session_id, tool_call_id) debe existir a nivel de modelo/migración.
        """
        rec = (
            db.query(ToolExecution)
            .filter_by(session_id=session_id, tool_call_id=tool_call_id)
            .first()
        )
        if rec:
            return rec, False

        rec = ToolExecution(
            session_id=session_id,
            tool_call_id=tool_call_id,
            tool_name=tool_name,
            status="running",
            result_json=None,
        )
        db.add(rec)
        try:
            db.commit()
            db.refresh(rec)
            return rec, True
        except IntegrityError:
            # Otra transacción llegó primero (carrera); recuperamos
            db.rollback()
            rec = (
                db.query(ToolExecution)
                .filter_by(session_id=session_id, tool_call_id=tool_call_id)
                .first()
            )
            return rec, False  # type: ignore[return-value]

    def finish(
        self,
        db: Session,
        *,
        rec: ToolExecution,
        result: Any,
        status: str = "ok",
        fingerprint: Optional[str] = None,
        user_id: Optional[str] = None,
    ) -> ToolExecution:
        """
        Finaliza la ejecución guardando resultado (JSON o texto), status y (opcionalmente) fingerprint/user_id.
        Úsalo tras ejecutar la tool real o para cerrar con error.
        """
        rec.status = status
        if fingerprint:
            rec.fingerprint = fingerprint
        if user_id:
            rec.user_id = user_id

        if isinstance(result, (dict, list)):
            rec.result_json = json.dumps(jsonable_encoder(result), ensure_ascii=False)
        else:
            rec.result_json = None if result is None else str(result)

        db.commit()
        db.refresh(rec)
        return rec

    # ---------------------------------------------------------------------
    # Dedupe semántico (fingerprint) – agnóstico de estrategia
    # ---------------------------------------------------------------------
    def already_done(
        self,
        db: Session,
        *,
        tool_name: str,
        fingerprint: str,
        scope: str = "user",  # "user" | "session"
        user_id: Optional[str] = None,
        session_id: Optional[str] = None,
        success_statuses: Optional[List[str]] = None,  # p.ej. ["ok","already_current"]
        cooldown_seconds: int = 0,
    ) -> bool:
        """
        Devuelve True si hay una ejecución previa “exitosa” con el mismo fingerprint
        en el ámbito indicado (user|session). Si cooldown_seconds > 0, bloquea
        re-ejecuciones idénticas durante ese periodo.
    
        NOTA: 'fingerprint' debe venir ya calculado por capas superiores  
        """
        if success_statuses is None:
            success_statuses = ["ok", "already_current"]

        q = db.query(ToolExecution).filter(
            ToolExecution.tool_name == tool_name,
            ToolExecution.fingerprint == fingerprint,
        )
        if scope == "user":
            if not user_id:
                return False
            q = q.filter(ToolExecution.user_id == user_id)
        else:
            if not session_id:
                return False
            q = q.filter(ToolExecution.session_id == session_id)

        rec = q.order_by(ToolExecution.created_at.desc()).first()
        if not rec:
            return False

        if rec.status not in success_statuses:
            return False
        rec_utc = rec.created_at
        if rec_utc.tzinfo  is None:
            rec_utc = rec_utc.replace(tzinfo=timezone.utc)  
 

        if cooldown_seconds > 0 and rec.created_at:
            if (datetime.now(timezone.utc) - rec_utc) < timedelta(seconds=cooldown_seconds):
                return True
            # Si expiró el cooldown, permitimos nueva ejecución.
            return False

        # Sin cooldown, consideramos duplicado válido.
        return True

    def record_success(
        self,
        db: Session,
        *,
        tool_name: str,
        fingerprint: Optional[str],
        status: str,                # "ok" | "already_current"
        session_id: str,
        user_id: Optional[str] = None,
        tool_call_id: Optional[str] = None,
        result: Optional[Any] = None,
        args_norm: Optional[Dict[str, Any]] = None,
    ) -> ToolExecution:
        """
        Inserta/actualiza un registro de éxito para dedupe futuro.
        - Si existe (session_id, tool_call_id), actualiza.
        - Si no, crea uno nuevo (útil para ToolMessage sintéticos).
        """
        rec: Optional[ToolExecution] = None
        if tool_call_id:
            rec = (
                db.query(ToolExecution)
                .filter_by(session_id=session_id, tool_call_id=tool_call_id)
                .first()
            )

        payload = result
        if payload is None and args_norm is not None:
            payload = {"args_norm": args_norm}

        if rec is None:
            rec = ToolExecution(
                session_id=session_id,
                tool_call_id=tool_call_id or f"synthetic_{tool_name[:24]}",
                tool_name=tool_name,
                fingerprint=fingerprint,
                user_id=user_id,
                status=status,
                result_json=json.dumps(payload, ensure_ascii=False) if isinstance(payload, (dict, list)) else (None if payload is None else str(payload)),
            )
            db.add(rec)
        else:
            rec.fingerprint = fingerprint or rec.fingerprint
            rec.user_id = user_id or rec.user_id
            rec.status = status
            rec.result_json = json.dumps(payload, ensure_ascii=False) if isinstance(payload, (dict, list)) else (None if payload is None else str(payload))

        db.commit()
        db.refresh(rec)
        return rec

    # ---------------------------------------------------------------------
    # Lectura auxiliar
    # ---------------------------------------------------------------------
    def get_last_by_fingerprint(
        self,
        db: Session,
        *,
        tool_name: str,
        fingerprint: str,
        scope: str = "user",
        user_id: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> Optional[ToolExecution]:
        """
        Devuelve el último ToolExecution con ese fingerprint (por scope).
        """
        q = db.query(ToolExecution).filter(
            ToolExecution.tool_name == tool_name,
            ToolExecution.fingerprint == fingerprint,
        )
        if scope == "user":
            if not user_id:
                return None
            q = q.filter(ToolExecution.user_id == user_id)
        else:
            if not session_id:
                return None
            q = q.filter(ToolExecution.session_id == session_id)

        return q.order_by(ToolExecution.created_at.desc()).first()

    @staticmethod
    def try_parse_result(rec: ToolExecution) -> Optional[Any]:
        """
        Devuelve el 'result_json' como objeto Python (si es JSON válido),
        o None si no hay resultado o no es JSON.
        """
        if not rec.result_json:
            return None
        try:
            return json.loads(rec.result_json)
        except Exception:
            return None


crud_tool_execution = ToolExecutionCRUD()
