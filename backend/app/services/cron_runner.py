# app/services/cron_runner.py
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any, Optional
import json
import os
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session
from sqlalchemy import and_, select, func

from app.models.scheduled_event import ScheduledEvent
from app.models.user import User
from app.models.usuario_canal import UsuarioCanal, CanalAcceso
from app.models.servicio_asignado import ServicioAsignado
from app.models.empresa import Empresa

from app.core.config import settings
from app.utils.utils import send_email, render_email_template
from app.core.settings_from_db import SettingsFromDB
from app.services.action_tokens import create_action_token
from app.services.meta_service import send_meta_message, send_whatsapp_order_confirmation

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


def _format_scheduled_at(dt: Optional[datetime], tz_name: str = "UTC") -> str:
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
                ScheduledEvent.run_dt_utc <= datetime.utcnow(),
            )
        )
        .order_by(ScheduledEvent.run_dt_utc.asc())
        .all()
    )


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
        user_id=str(user.id),
        empresa_id=str(empresa_id),
        orden_id=str(order_id),
        dominio=dominio,
        action="cancel",
        expires_minutes=24 * 60,
        ev_id=str(ev.id),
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
    tz_name: str = "UTC",
) -> tuple[str, str]:
    """
    Crea asunto+HTML con la plantilla 'confirmacion_orden.html' (usa render_email_template("confirmacion_orden", ...)).
    Inyecta: order_id, scheduled_at, confirm_url, cancel_url y contexto básico.
    """
    payload = _parse_payload(ev.payload)
    order_id = str(payload.get("orden_id") or payload.get("order_id") or "")
    order_number = str(payload.get("order_number") or payload.get("codigo") or "")
    texto = payload.get("texto") or payload.get("text") or "Tienes una cita pendiente de confirmación."

    planned_dt = _get_planned_dt(db=db, orden_id=order_id)
    scheduled_at = _format_scheduled_at(planned_dt, tz_name=tz_name)
    confirm_url = _build_confirm_url(ev, user, empresa_id, dominio, order_id, channel=channel)
    cancel_url = _build_cancel_url(ev, user, empresa_id, dominio, order_id, channel=channel)

    subject = f"[{settings.PROJECT_NAME}] Confirmación de cita"
    html = render_email_template(
        template_name="confirmacion_orden.html",
        context={
            "order_id": order_id,
            "order_number": order_number,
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
    tz_name: str,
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
        return _build_confirmation_email(ev=ev, user=user, empresa_id=empresa_id, dominio=dominio, db=db, tz_name=tz_name)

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
    empresa_tz = SettingsFromDB.get_empresa_timezone(db, empresa_id)

    eventos = _due_today_query(db, empresa_id=empresa_id, today=None, nowt=None)
    processed = 0
    details: list[dict[str, Any]] = []

    # Empresa (para plantilla de WhatsApp y credenciales)
    empresa: Empresa | None = db.get(Empresa, empresa_id)

    for ev in eventos:
        info: dict[str, Any] = {
            "ev_id": str(getattr(ev, "id", None)),
            "event_type": getattr(ev, "event_type", None),
            "user_id": str(getattr(ev, "user_id", None)),
            "run_date": str(getattr(ev, "run_date", None)),
            "run_time": str(getattr(ev, "run_time", None)),
            "preferred_channel": None,
            "order_id": None,
            "order_number": None,
            "status": "pending",
        }

        try:
            # Ajusta run_date/run_time al TZ de la empresa para trazas y plantillas
            if getattr(ev, "run_dt_utc", None):
                try:
                    local_run = ev.run_dt_utc.replace(tzinfo=timezone.utc).astimezone(ZoneInfo(empresa_tz))
                except Exception:
                    local_run = ev.run_dt_utc.replace(tzinfo=timezone.utc)
                ev.run_date = local_run.date()
                ev.run_time = local_run.time().replace(microsecond=0)

            payload = _parse_payload(ev.payload)
            order_id = str(payload.get("orden_id") or payload.get("order_id") or "")
            order_number = str(payload.get("order_number") or payload.get("codigo") or "")
            preferred_channel = (payload.get("preferred_channel") or "").lower().strip()
            info["preferred_channel"] = preferred_channel
            info["order_number"] = order_number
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
                    db.add(ev)
                    db.commit()
                if debug or dry_run:
                    details.append(info)
                continue

            # -------- Rama WhatsApp (plantilla si existe; si no, texto) --------
            if preferred_channel == "whatsapp":
                to_phone = _resolve_phone_for_user(db, empresa_id, str(user.id))
                info["phone"] = to_phone

                if to_phone:
                    planned_dt = _get_planned_dt(db, order_id)
                    scheduled_at = _format_scheduled_at(planned_dt, tz_name=empresa_tz)
                    confirm_url = _build_confirm_url(ev, user, empresa_id, dominio, order_id, channel="whatsapp")
                    cancel_url = _build_cancel_url(ev, user, empresa_id, dominio, order_id, channel="whatsapp")

                    tpl_name = getattr(empresa, "whatsapp_template_confirm_name", None) if empresa else None
                    tpl_lang = (getattr(empresa, "whatsapp_template_confirm_lang", None) or "es") if empresa else "es"
                    info["used_template"] = bool(tpl_name)
                    info["template_name"] = tpl_name
                    info["template_lang"] = tpl_lang

                    if not dry_run:
                        try:
                            if empresa and tpl_name:
                                # Enviar usando plantilla registrada para esta empresa
                                send_whatsapp_order_confirmation(
                                    empresa=empresa,
                                    to=to_phone,
                                    nombre=user.full_name or user.email or "",
                                    scheduled_at=scheduled_at,
                                    confirm_url=confirm_url,
                                    cancel_url=cancel_url,
                                )
                                logger.info(
                                    "[CRON] WA(template) → user_id=%s phone=%s tpl=%s/%s",
                                    ev.user_id,
                                    to_phone,
                                    tpl_name,
                                    tpl_lang,
                                )
                                _maybe_send_dev_copy(
                                    subject=f"WhatsApp (TPL {tpl_name}) orden #{order_id}",
                                    html=(
                                        "<p>Se envió <b>plantilla de WhatsApp</b>:</p>"
                                        f"<ul>"
                                        f"<li>to: {to_phone}</li>"
                                        f"<li>template: {tpl_name} ({tpl_lang})</li>"
                                        f"<li>order_number: {order_number}</li>"
                                        f"<li>order_id: {order_id}</li>"
                                        f"<li>scheduled_at: {scheduled_at}</li>"
                                        f"<li>confirm_url: {confirm_url}</li>"
                                        f"<li>cancel_url: {cancel_url}</li>"
                                        f"</ul>"
                                    ),
                                    to_hint=None,
                                )
                            else:
                                # Fallback: texto plano por Graph API
                                text = (
                                    "✅ Confirmación de cita\n\n"
                                    f"Orden: {order_number} / #{order_id}\n"
                                    f"Fecha y hora programadas: {scheduled_at}\n\n"
                                    f"✔ Confirmar: {confirm_url}\n"
                                    f"✖ Cancelar: {cancel_url}"
                                )
                                if empresa:
                                    send_meta_message(
                                        empresa=empresa,
                                        canal="whatsapp",
                                        to=to_phone,
                                        message=text,
                                    )
                                else:
                                    raise RuntimeError("Empresa no encontrada para envío por WhatsApp")

                                _maybe_send_dev_copy(
                                    subject=f"WhatsApp (texto) orden {order_number} / #{order_id}",
                                    html=f"<p>Se envió por WhatsApp a {to_phone}:</p><pre>{text}</pre>",
                                    to_hint=None,
                                )
                                logger.info(
                                    "[CRON] WA(text) → user_id=%s phone=%s",
                                    ev.user_id,
                                    to_phone,
                                )

                            # Marcar como enviado
                            ev.sent = True
                            ev.sent_at = datetime.utcnow()
                            db.add(ev)
                            db.commit()
                            processed += 1
                        except Exception as e:
                            # Si la plantilla falla, intentar fallback a texto una vez
                            if tpl_name:
                                logger.exception("[CRON] Error con plantilla WhatsApp. Fallback a texto: %s", e)
                                try:
                                    text = (
                                        "✅ Confirmación de cita\n\n"
                                        f"Orden: {order_number} / #{order_id}\n"
                                        f"Fecha y hora programadas: {scheduled_at}\n\n"
                                        f"✔ Confirmar: {confirm_url}\n"
                                        f"✖ Cancelar: {cancel_url}"
                                    )
                                    if empresa:
                                        send_meta_message(
                                            empresa=empresa,
                                            canal="whatsapp",
                                            to=to_phone,
                                            message=text,
                                        )
                                    else:
                                        raise RuntimeError("Empresa no encontrada para envío por WhatsApp")

                                    _maybe_send_dev_copy(
                                        subject=f"WhatsApp (fallback texto) orden {order_number} / #{order_id}",
                                        html=f"<p>Fallback texto a {to_phone}:</p><pre>{text}</pre>",
                                        to_hint=None,
                                    )
                                    logger.info(
                                        "[CRON] WA(fallback-text) → user_id=%s phone=%s",
                                        ev.user_id,
                                        to_phone,
                                    )
                                    ev.sent = True
                                    ev.sent_at = datetime.utcnow()
                                    db.add(ev)
                                    db.commit()
                                    processed += 1
                                except Exception:
                                    db.rollback()
                                    raise
                            else:
                                db.rollback()
                                raise

                    # Resumen (dry/debug)
                    info.update({
                        "status": "sent" if not dry_run else "dry",
                        "channel": "whatsapp",
                        "scheduled_at": scheduled_at,
                        "confirm_url": confirm_url if debug or dry_run else None,
                        "cancel_url": cancel_url if debug or dry_run else None,
                    })
                    if debug or dry_run:
                        details.append(info)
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
                    db.add(ev)
                    db.commit()
                if debug or dry_run:
                    details.append(info)
                continue

            # Construir correo
            subject, html = _build_confirmation_email(
                ev=ev,
                user=user,
                empresa_id=empresa_id,
                dominio=dominio,
                db=db,
                channel=preferred_channel or "email",
                tz_name=empresa_tz,
            )

            if not dry_run:
                send_email(email_to=to_email, subject=subject, html_content=html, db=db, empresa_id=empresa_id)
                _maybe_send_dev_copy(subject=subject, html=html, to_hint=to_email)
                logger.info(f"[CRON] Email → user_id={ev.user_id} email={to_email}")
                ev.sent = True
                ev.sent_at = datetime.utcnow()
                db.add(ev)
                db.commit()
                processed += 1

            info.update({"status": "sent" if not dry_run else "dry", "channel": "email"})
            if debug or dry_run:
                details.append(info)

        except Exception as e:
            db.rollback()
            info.update({"status": "error", "error": str(e)})
            logger.exception("[CRON] Error en ev_id=%s", getattr(ev, "id", None))
            if debug or dry_run:
                details.append(info)
            continue

    out = {"processed": processed, "count": len(eventos)}
    if debug or dry_run:
        out["details"] = details
    return out
