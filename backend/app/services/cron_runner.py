# app/services/cron_runner.py
from __future__ import annotations

from datetime import date, datetime
from typing import Any, Optional
import json
import os
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session
from sqlalchemy import and_, or_, select, func

from app.models.scheduled_event import ScheduledEvent
from app.models.user import User
from app.models.usuario_canal import UsuarioCanal, CanalAcceso
from app.models.servicio_asignado import ServicioAsignado

from app.core.config import settings
from app.utils.utils import send_email, render_email_template
from app.services.action_tokens import create_action_token

import logging

logger = logging.getLogger(__name__)


# -------------------- Helpers de fecha/hora --------------------

def _get_planned_dt(db: Session, orden_id: str) -> Optional[datetime]:
    """
    Devuelve datetime UTC (aware) combinando fecha + hora_inicio de la primera
    asignación (ordenada por fecha/hora ASC) asociada a la orden.
    """
    asig = (
        db.execute(
            select(ServicioAsignado)
            .where(ServicioAsignado.orden_id == orden_id)
            .order_by(ServicioAsignado.fecha.asc(), ServicioAsignado.hora_inicio.asc())
        )
        .scalars()
        .first()
    )
    if not asig or not asig.fecha or not asig.hora_inicio:
        return None
    # UTC (aware)
    return datetime.combine(asig.fecha, asig.hora_inicio).replace(tzinfo=ZoneInfo("UTC"))


def _format_scheduled_at(dt: Optional[datetime], tz_name: str = "Europe/Madrid") -> str:
    if not dt:
        return "—"
    try:
        local = dt.astimezone(ZoneInfo(tz_name))
    except Exception:
        local = dt
    return local.strftime("%d/%m/%Y %H:%M")


# -------------------- Helpers varios --------------------

def _parse_payload(raw: Optional[str]) -> dict[str, Any]:
    if not raw:
        return {}
    try:
        return json.loads(raw)
    except Exception:
        # texto plano
        return {"text": str(raw)}


def _due_today_query(db: Session, empresa_id: str, today: date, nowt) -> list[ScheduledEvent]:
    return (
        db.query(ScheduledEvent)
        .filter(
            and_(
                ScheduledEvent.empresa_id == empresa_id,
                ScheduledEvent.sent == False,  # noqa: E712
                or_(
                    ScheduledEvent.run_date < today,
                    and_(
                        ScheduledEvent.run_date == today,
                        or_(
                            ScheduledEvent.run_time == None,   # noqa: E711
                            ScheduledEvent.run_time <= nowt,
                        ),
                    ),
                ),
            )
        )
        .all()
    )

def _maybe_send_dev_copy(*, subject: str, html: str, to_hint: str | None = None) -> None:
    """
    Si existe DEBUG_EMAIL_COPY en settings o en el entorno, envía una copia del correo.
    No falla si no está configurado.
    """
    dev_copy = getattr(settings, "DEBUG_EMAIL_COPY", None) or os.getenv("DEBUG_EMAIL_COPY")
    if not dev_copy:
        return
    try:
        # Evitar envío duplicado si el destino ya es el mismo
        if to_hint and str(to_hint).strip().lower() == str(dev_copy).strip().lower():
            return
        send_email(email_to=dev_copy, subject=f"[COPIA cron] {subject}", html_content=html)
        logger.info(f"[CRON] Enviada copia a DEBUG_EMAIL_COPY={dev_copy}")
    except Exception:
        logger.exception("[CRON] No se pudo enviar la copia de depuración")

def _resolve_email_for_user(db: Session, empresa_id: str, user: Optional[User]) -> Optional[str]:
    """
    Prioriza user.email; si no hay, intenta canal 'web' (canal_id = email).
    """
    if not user:
        return None
    if getattr(user, "email", None):
        return user.email

    uc = (
        db.query(UsuarioCanal)
        .filter(
            UsuarioCanal.empresa_id == empresa_id,
            UsuarioCanal.user_id == user.id,
            UsuarioCanal.canal == CanalAcceso.web,
        )
        .first()
    )
    log_email = getattr(uc, "canal_id", None) if uc else None
    logger.info(f"[CRON] Destino por canal web → user_id={getattr(user, 'id', '-') } email={log_email or '-'}")
    return uc.canal_id if uc and uc.canal_id else None

def _maybe_send_dev_copy(*, subject: str, html: str, to_hint: str | None = None) -> None:
    """
    Envía una copia si DEBUG_EMAIL_COPY está configurado.
    Loguea siempre el resultado (enviado / omitido / no configurado).
    """
    try:
        dev_copy = (getattr(settings, "DEBUG_EMAIL_COPY", None) or os.getenv("DEBUG_EMAIL_COPY") or "").strip()
    except Exception:
        dev_copy = (os.getenv("DEBUG_EMAIL_COPY") or "").strip()

    if not dev_copy:
        logger.info("[CRON] DEBUG_EMAIL_COPY no configurado: no se envía copia")
        return
    try:
        if to_hint and str(to_hint).strip().lower() == dev_copy.lower():
            logger.info(f"[CRON] Copia omitida: destino principal == DEBUG_EMAIL_COPY ({dev_copy})")
            return
        send_email(email_to=dev_copy, subject=f"[COPIA cron] {subject}", html_content=html)
        logger.info(f"[CRON] Enviada copia a DEBUG_EMAIL_COPY={dev_copy}")
    except Exception:
        logger.exception("[CRON] No se pudo enviar la copia de depuración")


def _only_digits(s: Any) -> str:
    return "".join(ch for ch in str(s or "") if ch.isdigit())


def _resolve_phone_for_user(db: Session, empresa_id: str, user_id: str) -> Optional[str]:
    """
    Obtiene el número de WhatsApp desde usuarios_canal:
      - match por empresa_id + user_id
      - canal in {'whatsapp','whastapp','wa','wp'}
      - devuelve canal_id normalizado a dígitos
      - si hay varias filas y existe updated_at, preferimos la más reciente
    """
    q = (
        db.query(UsuarioCanal.canal_id)
        .filter(
            UsuarioCanal.empresa_id == empresa_id,
            UsuarioCanal.user_id == user_id,
            func.lower(UsuarioCanal.canal).in_(["whatsapp", "whastapp", "wa", "wp"]),
        )
    )
    try:
        if hasattr(UsuarioCanal, "updated_at"):
            q = q.order_by(UsuarioCanal.updated_at.desc())
    except Exception:
        pass

    row = q.first()
    phone = row[0] if row else None
    return _only_digits(phone) if phone else None


# TODO: Integración WhatsApp (stub). Si no existe, se usa email como fallback.(PENDIENTE)
try:
    from app.integrations.whatsapp import send_whatsapp_message  # firma: (to:str, text:str) -> None
except Exception:
    send_whatsapp_message = None  # type: ignore


def _build_confirm_url(ev: ScheduledEvent, user: User, empresa_id: str, dominio: str, order_id: str, *, channel: str) -> str:
    """
    Construye la URL de confirmación firmada para el usuario.
    """
    t_confirm = create_action_token(
        user_id=str(user.id),
        empresa_id=str(empresa_id),
        orden_id=str(order_id),
        dominio=dominio,
        action="confirm",
        expires_minutes=24 * 60,
        ev_id=str(ev.id),
    )
    base = f"{getattr(settings, 'BACKEND_URL', 'http://localhost:8000')}/api/v1/{dominio}/actions"
    return f"{base}/confirm?{urlencode({'token': t_confirm, 'ev_id': str(ev.id), 'ch': channel})}"

def _build_cancel_url(ev: ScheduledEvent, user: User, empresa_id: str, dominio: str, order_id: str, *, channel: str) -> str:
    t = create_action_token(
        user_id=str(user.id), empresa_id=str(empresa_id), orden_id=str(order_id),
        dominio=dominio, action="cancel", expires_minutes=24*60, ev_id=str(ev.id),
    )
    base = f"{settings.BACKEND_URL}/api/v1/{dominio}/actions"
    return f"{base}/cancel?{urlencode({'token': t, 'ev_id': str(ev.id), 'ch': channel})}"

# -------------------- Construcción de mensajes --------------------

def _build_confirmation_email(
    *,
    ev: ScheduledEvent,
    user: User,
    empresa_id: str,
    dominio: str,
    db: Session,
    channel: str = "email",
) -> tuple[str, str]:
    """
    Crea asunto+HTML con la plantilla 'confirmacion_orden.html' (usa render_email_template("confirmacion_orden", ...)).
    Inyecta: order_id, scheduled_at, confirm_url, y contexto básico.
    """
    payload = _parse_payload(ev.payload)
    order_id = str(payload.get("orden_id") or payload.get("order_id") or "")
    texto = payload.get("texto") or payload.get("text") or "Tienes una cita pendiente de confirmación."

    planned_dt = _get_planned_dt(db=db, orden_id=order_id)
    scheduled_at = _format_scheduled_at(planned_dt)
    confirm_url = _build_confirm_url(ev, user, empresa_id, dominio, order_id, channel=channel)
    cancel_url = _build_cancel_url(ev, user, empresa_id, dominio, order_id, channel=channel)

    subject = f"[{settings.PROJECT_NAME}] Confirmación de cita"
    html = render_email_template(
        template_name="confirmacion_orden.html",
        context={
            "order_id": order_id,
            "scheduled_at": scheduled_at,
            "confirm_url": confirm_url,
            "cancel_url": cancel_url,
            "nombre": user.full_name or user.email or "",
            "texto": texto,
        },
    )
    return subject, html


def _build_email(
    *,
    ev: ScheduledEvent,
    user: User,
    empresa_id: str,
    dominio: str,
    db: Session,
) -> tuple[str, str]:
    """
    Construye asunto+HTML genérico o de confirmación (según event_type).
    - event_type de confirmación → usa _build_confirmation_email
    - si payload trae subject/html → se respetan
    - si solo text/url → construye un HTML simple
    """
    payload = _parse_payload(ev.payload)

    etype = (ev.event_type or "").lower().strip()
    if etype in {"order_pre_confirmation", "order_confirmation", "order.confirmation", "confirm_order", "confirmar_orden"}:
        return _build_confirmation_email(ev=ev, user=user, empresa_id=empresa_id, dominio=dominio, db=db)

    subject = payload.get("subject")
    html = payload.get("html")
    if subject and html:
        return str(subject), str(html)

    # fallback con text/url
    text = payload.get("texto") or payload.get("text")
    url = payload.get("url") or payload.get("link")
    if not subject:
        subject = f"[{settings.PROJECT_NAME}] Recordatorio / Confirmación"
    if not html:
        greeting = f"Hola {user.full_name or user.email}," if (user and (user.full_name or user.email)) else "Hola,"
        parts = [f"<p>{greeting}</p>"]
        if text:
            parts.append(f"<p>{text}</p>")
        else:
            parts.append("<p>Tienes un evento pendiente.</p>")
        if url:
            parts.append(f'<p>Gestiona aquí: <a href="{url}">{url}</a></p>')
        html = "".join(parts)

    return str(subject), str(html)


# -------------------- Proceso principal --------------------

def process_due_events(
    db: Session,
    empresa_id: str,
    dominio: str,
    *,
    debug: bool = False,
    dry_run: bool = False,
) -> dict[str, Any]:
    """
    Procesa y envía eventos vencidos.
    - debug=True: devuelve 'details' con el diagnóstico por evento.
    - dry_run=True: no envía nada ni marca 'sent'; útil para pruebas (implica debug).
    """
    today = date.today()
    nowt = datetime.now().time()

    eventos = _due_today_query(db, empresa_id=empresa_id, today=today, nowt=nowt)
    processed = 0
    details: list[dict[str, Any]] = []

    for ev in eventos:
        info: dict[str, Any] = {
            "ev_id": str(getattr(ev, "id", None)),
            "event_type": getattr(ev, "event_type", None),
            "user_id": str(getattr(ev, "user_id", None)),
            "run_date": str(getattr(ev, "run_date", None)),
            "run_time": str(getattr(ev, "run_time", None)),
            "preferred_channel": None,
            "order_id": None,
            "status": "pending",
        }

        try:
            payload = _parse_payload(ev.payload)
            order_id = str(payload.get("orden_id") or payload.get("order_id") or "")
            preferred_channel = (payload.get("preferred_channel") or "").lower().strip()
            info["preferred_channel"] = preferred_channel
            info["order_id"] = order_id

            # cargar usuario
            user: Optional[User] = (
                db.query(User)
                .filter(User.id == ev.user_id, User.empresa_id == ev.empresa_id)
                .first()
            )
            if not user:
                info.update({"status": "skipped", "reason": "user_not_found"})
                # para evitar loops, marcamos enviado SOLO si no es dry_run
                if not dry_run:
                    ev.sent = True
                    ev.sent_at = datetime.utcnow()
                    db.add(ev); db.commit()
                if debug or dry_run: details.append(info)
                continue

            # -------- Rama WhatsApp --------
            if preferred_channel == "whatsapp" and 'send_whatsapp_message' in globals() and send_whatsapp_message:
                to_phone = _resolve_phone_for_user(db, empresa_id, str(user.id))
                info["phone"] = to_phone
                if to_phone:
                    planned_dt = _get_planned_dt(db, order_id)
                    info["scheduled_at"] = _format_scheduled_at(planned_dt)
                    confirm_url = _build_confirm_url(ev, user, empresa_id, dominio, order_id, channel="whatsapp")
                    cancel_url = _build_cancel_url(ev, user, empresa_id, dominio, order_id, channel="whatsapp")
                    info["confirm_url"] = confirm_url

                    text = (
                        "✅ Confirmación de cita\n\n"
                        f"Orden: #{order_id}\n"
                        f"Fecha y hora programadas: {info['scheduled_at']}\n\n"
                        f"✔ Confirmar: {confirm_url}\n"
                        f"✖ Cancelar: {cancel_url}"
                    )
                    if not dry_run:
                        send_whatsapp_message(to=to_phone, text=text)
                        _maybe_send_dev_copy(
                            subject=f"WhatsApp (copia) orden #{order_id}",
                            html=f"<p>Se envió por WhatsApp a {to_phone}:</p><pre>{text}</pre>",
                            to_hint=None,
                        )
                        logger.info(f"[CRON] WA → user_id={ev.user_id} phone={to_phone}")
                        ev.sent = True
                        ev.sent_at = datetime.utcnow()
                        db.add(ev); db.commit()
                        processed += 1
                    info.update({"status": "sent" if not dry_run else "dry", "channel": "whatsapp"})
                    if debug or dry_run: details.append(info)
                    continue
                else:
                    info.update({"status": "fallback", "reason": "no_whatsapp_phone"})

            # -------- Rama Email (default/fallback) --------
            to_email = _resolve_email_for_user(db, empresa_id, user)
            info["email"] = to_email

            if not to_email:
                info.update({"status": "skipped", "reason": "no_email_destination"})
                if not dry_run:
                    ev.sent = True
                    ev.sent_at = datetime.utcnow()
                    db.add(ev); db.commit()
                if debug or dry_run: details.append(info)
                continue

            # Construir correo
            subject, html = _build_confirmation_email(ev=ev, user=user, empresa_id=empresa_id, dominio=dominio, db=db, channel=preferred_channel)

            if not dry_run:
                send_email(email_to=to_email, subject=subject, html_content=html)
                _maybe_send_dev_copy(subject=subject, html=html, to_hint=to_email)
                logger.info(f"[CRON] Email → user_id={ev.user_id} email={to_email}")
                ev.sent = True
                ev.sent_at = datetime.utcnow()
                db.add(ev); db.commit()
                processed += 1

            info.update({"status": "sent" if not dry_run else "dry", "channel": "email"})
            if debug or dry_run: details.append(info)

        except Exception as e:
            db.rollback()
            info.update({"status": "error", "error": str(e)})
            logger.exception("[CRON] Error en ev_id=%s", getattr(ev, "id", None))
            if debug or dry_run: details.append(info)
            continue

    out = {"processed": processed, "count": len(eventos)}
    if debug or dry_run:
        out["details"] = details
    return out
