# app/helpers/scheduled_confirmation.py
from __future__ import annotations

from datetime import datetime, timedelta, timezone, time as _time
from typing import Optional, Any
import json

from sqlalchemy.orm import Session
from sqlalchemy import select, func

from app.utils.logger import logger

# Modelos
from app.models.scheduled_event import ScheduledEvent
from app.models.usuario_canal import UsuarioCanal, CanalAcceso
from app.models.servicio_asignado import ServicioAsignado


# ---------- utilidades internas mínimas ----------

def _first_attr(obj: Any, names: list[str]):
    for n in names:
        if hasattr(obj, n):
            return getattr(obj, n)
    return None

def _only_digits(s) -> str:
    return "".join(ch for ch in str(s or "") if ch.isdigit())

def _get_planned_dt(db: Session, orden) -> Optional[datetime]:
    """
    Obtiene SIEMPRE la fecha/hora planificada desde la tabla servicio_asignado:
      - Busca por orden_id.
      - Si hay varias, toma la más próxima (fecha ASC, hora_inicio ASC).
    """
    try:
        orden_id = getattr(orden, "id", None)
        if not orden_id:
            return None

        # 1) Usa relación ya cargada si está disponible
        asignacion = None
        for rel in ("asignacion", "servicio_asignado"):
            if hasattr(orden, rel) and getattr(orden, rel) is not None:
                v = getattr(orden, rel)
                asignacion = v[0] if isinstance(v, list) and v else (v if not isinstance(v, list) else None)
                if asignacion:
                    break

        # 2) Si no hay relación, consulta la tabla directamente
        if asignacion is None:
            asignacion = (
                db.execute(
                    select(ServicioAsignado)
                    .where(ServicioAsignado.orden_id == orden_id)
                    .order_by(ServicioAsignado.fecha.asc(), ServicioAsignado.hora_inicio.asc())
                )
                .scalars()
                .first()
            )

        if asignacion and getattr(asignacion, "fecha", None) and getattr(asignacion, "hora_inicio", None):
            f = asignacion.fecha
            h = asignacion.hora_inicio
            # Combina date + time en UTC (naive -> UTC)
            return datetime.combine(f, h).replace(tzinfo=timezone.utc)

        logger.warning("No se encontró fecha/hora en servicio_asignado para orden_id=%s", orden_id)
    except Exception:
        logger.exception("No se pudo resolver fecha/hora desde servicio_asignado (orden_id=%s)", getattr(orden, "id", None))
    return None


def _resolve_target_user_id(db: Session, orden) -> Optional[str]:
    """
    user_id destinatario (prioridad):
      0) orden.user_id / usuario_id / created_by_user_id / created_by / owner_user_id
      1) orden.cuenta.user_id
      2) UsuarioCanal por canal de origen (whatsapp → teléfono; web/email → email)
      3) Como último intento, probar el otro canal por si hay mapeo previo.
    """
    # 0) user_id directamente en la orden
    direct_uid = _first_attr(orden, [
        "user_id", "usuario_id", "created_by_user_id", "created_by", "owner_user_id",
        "cuenta_user_id",
    ])
    if direct_uid:
        return str(direct_uid)

    # 1) user_id en la cuenta asociada
    try:
        cuenta = getattr(orden, "cuenta", None)
        if cuenta and getattr(cuenta, "user_id", None):
            return str(cuenta.user_id)
    except Exception:
        cuenta = None  # continuamos con fallbacks

    empresa_id = getattr(orden, "empresa_id", None)
    if not empresa_id:
        return None

    # Datos de contacto posibles (en orden o cuenta)
    email = (
        _first_attr(orden, ["email_contacto", "email"])
        or (getattr(cuenta, "email", None) if cuenta else None)
    )
    telefono = (
        _first_attr(orden, ["telefono_contacto", "telefono", "movil"])
        or (getattr(cuenta, "telefono", None) if cuenta else None)
        or (getattr(cuenta, "movil", None) if cuenta else None)
    )

    # 2) Buscar por el canal de origen preferido
    try:
        channel = _detect_origin_channel(orden)
        if channel == "whatsapp" and telefono is not None and CanalAcceso is not None:
            uid = (
                db.execute(
                    select(UsuarioCanal.user_id).where(
                        UsuarioCanal.empresa_id == empresa_id,
                        func.lower(UsuarioCanal.canal) == func.lower(str(getattr(CanalAcceso, "whatsapp", "whatsapp"))),
                        UsuarioCanal.canal_id == _only_digits(telefono),
                    )
                )
                .scalars()
                .first()
            )
            if uid:
                return str(uid)

        if channel == "email" and email is not None and CanalAcceso is not None:
            uid = (
                db.execute(
                    select(UsuarioCanal.user_id).where(
                        UsuarioCanal.empresa_id == empresa_id,
                        func.lower(UsuarioCanal.canal) == func.lower(str(getattr(CanalAcceso, "web", "web"))),
                        func.lower(UsuarioCanal.canal_id) == func.lower(str(email)),
                    )
                )
                .scalars()
                .first()
            )
            if uid:
                return str(uid)
    except Exception:
        pass

    # 3) Último intento: prueba el otro canal por si hay mapeo previo distinto del origen
    try:
        if email is not None and CanalAcceso is not None:
            uid = (
                db.execute(
                    select(UsuarioCanal.user_id).where(
                        UsuarioCanal.empresa_id == empresa_id,
                        func.lower(UsuarioCanal.canal) == func.lower(str(getattr(CanalAcceso, "web", "web"))),
                        func.lower(UsuarioCanal.canal_id) == func.lower(str(email)),
                    )
                )
                .scalars()
                .first()
            )
            if uid:
                return str(uid)
        if telefono is not None and CanalAcceso is not None:
            uid = (
                db.execute(
                    select(UsuarioCanal.user_id).where(
                        UsuarioCanal.empresa_id == empresa_id,
                        func.lower(UsuarioCanal.canal) == func.lower(str(getattr(CanalAcceso, "whatsapp", "whatsapp"))),
                        UsuarioCanal.canal_id == _only_digits(telefono),
                    )
                )
                .scalars()
                .first()
            )
            if uid:
                return str(uid)
    except Exception:
        pass

    return None


def _detect_origin_channel(orden) -> str:
    """
    'whatsapp' si la orden se generó por WhatsApp; 'email' si fue por web/correo.
    """
    canal = _first_attr(orden, ["canal_origen", "canal", "canal_acceso"])
    s = str(canal or "").lower()
    if "whatsapp" in s or s in {"wa", "wp"}:
        return "whatsapp"
    return "email"


# ---------- API: programar evento en creación ----------

def schedule_pre_confirmation_on_create(db: Session, orden, order_number) -> Optional[str]:
    """
    Programa un ScheduledEvent para solicitar confirmación a la cuenta en la mayor de:
      - ahora (momento de creación de la orden), y
      - (servicio_asignado.fecha + hora_inicio) - 24 horas.
    Canal preferido: 'whatsapp' si origen fue WhatsApp; 'email' si fue web/correo.
    """
    try:
        empresa_id = getattr(orden, "empresa_id", None)
        if not empresa_id:
            logger.warning("pre_on_create: orden sin empresa_id")
            return None

        user_id = _resolve_target_user_id(db, orden)
        if not user_id:
            logger.warning("pre_on_create: no se pudo resolver user_id (orden_id=%s)", getattr(orden, "id", None))
            return None

        # 'ahora' = momento de creación; usa campo si existe, si no el instante actual
        created_dt = _first_attr(orden, ["created_at", "fecha_creacion", "creada_en", "created_on"])
        if isinstance(created_dt, datetime):
            now_utc = created_dt if created_dt.tzinfo else created_dt.replace(tzinfo=timezone.utc)
        else:
            now_utc = datetime.now(timezone.utc)

        # planificada (desde servicio_asignado)
        planned = _get_planned_dt(db, orden)
        planned_minus_24 = planned - timedelta(hours=24) if planned else None

        # regla del máximo entre 'now_utc' y 'planned_minus_24'
        run_at = max(now_utc, planned_minus_24) if planned_minus_24 else now_utc

        channel = _detect_origin_channel(orden)

        run_dt_utc = run_at.astimezone(timezone.utc).replace(tzinfo=None)

        ev = ScheduledEvent(
            run_date=run_dt_utc.date(),
            run_time=_time(hour=run_dt_utc.hour, minute=run_dt_utc.minute, second=run_dt_utc.second),
            run_dt_utc=run_dt_utc,
            event_type="order_pre_confirmation",
            user_id=user_id,
            payload=json.dumps(
                {
                    "type": "order_pre_confirmation",
                    "requires_confirmation": True,
                    "order_id": str(getattr(orden, "id", "")),
                    "order_number": order_number,
                    "preferred_channel": channel,  # 'whatsapp' | 'email'
                    "text": "¿Puedes confirmar tu servicio? Responde SI o usa el enlace.",
                },
                ensure_ascii=False,
            ),
            empresa_id=empresa_id,
        )
        db.add(ev)
        db.commit()
        try:
            db.refresh(ev)
        except Exception:
            pass

        logger.info(
            "ScheduledEvent PRE-on-create creado: id=%s orden_id=%s orden_number=%s run=%s %s canal=%s",
            getattr(ev, "id", None),
            getattr(orden, "id", None),
            order_number,
            ev.run_date,
            ev.run_time,
            channel,
        )
        return str(getattr(ev, "id", None))
    except Exception:
        try:
            db.rollback()
        except Exception:
            pass
        logger.exception("pre_on_create: error creando evento (orden_id=%s, orden_number=%s) ", getattr(orden, "id", None), order_number)
        return None
