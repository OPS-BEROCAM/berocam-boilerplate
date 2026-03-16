import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional, Sequence, Mapping

from app.utils.logger import logger
import emails  # type: ignore
import jwt
from jinja2 import Template
from jwt.exceptions import InvalidTokenError

from app.core import security
from app.core.config import settings

import requests
from email.utils import formataddr  # noqa: F401 (por si se usa en otro sitio)
from msal import ConfidentialClientApplication
import base64


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def _email_http_timeout_seconds() -> float:
    try:
        return max(float(getattr(settings, "EMAIL_HTTP_TIMEOUT_SECONDS", 20)), 1.0)
    except Exception:
        return 20.0


def _smtp_timeout_seconds() -> float:
    try:
        return max(float(getattr(settings, "SMTP_TIMEOUT_SECONDS", 20)), 1.0)
    except Exception:
        return 20.0


@dataclass
class EmailData:
    html_content: str
    subject: str


def render_email_template(*, template_name: str, context: dict[str, Any]) -> str:
    template_str = (
        Path(__file__).parent / "email-templates" / "build" / template_name
    ).read_text()
    html_content = Template(template_str).render(context)
    return html_content


def get_graph_token() -> str:
    app = ConfidentialClientApplication(
        client_id=settings.MICROSOFT_CLIENT_ID,
        client_credential=settings.MICROSOFT_CLIENT_SECRET,
        authority=f"https://login.microsoftonline.com/{settings.MICROSOFT_TENANT_ID}",
    )
    result = app.acquire_token_for_client(scopes=["https://graph.microsoft.com/.default"])
    if "access_token" in result:
        return result["access_token"]
    raise Exception(f"Error obtaining token: {result.get('error_description') or result}")


def send_email(
    *,
    email_to: str,
    subject: str = "",
    html_content: str = "",
    inline_images: Optional[Sequence[Mapping[str, Any]]] = None,
    db=None,
    empresa_id=None,
) -> None:
    """
    Envía un correo HTML.

    inline_images: lista opcional de dicts con:
      - data: bytes de la imagen (obligatorio)
      - filename: nombre del fichero (opcional, por defecto 'image.png')
      - content_type: MIME type (opcional, por defecto 'image/png')
      - cid: content-id para usar como src="cid:..." en el HTML (opcional)
    """
    inline_images = list(inline_images or [])

    # Configuración por empresa (si se pasa db+empresa_id)
    emails_from_email = settings.EMAILS_FROM_EMAIL
    emails_from_name = settings.EMAILS_FROM_NAME
    smtp_host = settings.SMTP_HOST
    smtp_port = settings.SMTP_PORT
    smtp_user = settings.SMTP_USER
    smtp_password = settings.SMTP_PASSWORD
    smtp_tls = settings.SMTP_TLS
    smtp_ssl = settings.SMTP_SSL
    ms_client_id = settings.MICROSOFT_CLIENT_ID
    ms_client_secret = settings.MICROSOFT_CLIENT_SECRET
    ms_tenant_id = settings.MICROSOFT_TENANT_ID

    if db is not None and empresa_id is not None:
        try:
            from app.core.settings_from_db import SettingsFromDB
            cfg = SettingsFromDB.get_empresa_email_config(db, empresa_id)
            emails_from_email = cfg.get("emails_from_email") or emails_from_email
            emails_from_name = cfg.get("emails_from_name") or emails_from_name
            smtp_host = cfg.get("smtp_host") or smtp_host
            smtp_port = cfg.get("smtp_port") or smtp_port
            smtp_user = cfg.get("smtp_user") or smtp_user
            smtp_password = cfg.get("smtp_password") or smtp_password
            smtp_tls = cfg.get("smtp_tls") if cfg.get("smtp_tls") is not None else smtp_tls
            smtp_ssl = cfg.get("smtp_ssl") if cfg.get("smtp_ssl") is not None else smtp_ssl
            # Para credenciales Graph: si vienen desde la empresa, se usan; si no, no se cae a .env
            ms_client_id = cfg.get("microsoft_client_id")
            ms_client_secret = cfg.get("microsoft_client_secret")
            ms_tenant_id = cfg.get("microsoft_tenant_id")
        except Exception:
            logger.exception("[UTILS]: No se pudo cargar configuración SMTP por empresa; se usan valores de entorno")

    logger.info(f"[UTILS]: Enviando correo a {email_to} con asunto '{subject}'")
    if (
        ms_client_id
        and ms_client_secret
        and ms_tenant_id
        and emails_from_email
    ):
        logger.info("[UTILS]: ✉️ Enviando correo vía Microsoft Graph API")
        def _get_token(ci, cs, tenant):
            app = ConfidentialClientApplication(
                client_id=ci,
                client_credential=cs,
                authority=f"https://login.microsoftonline.com/{tenant}",
            )
            result = app.acquire_token_for_client(scopes=["https://graph.microsoft.com/.default"])
            if "access_token" in result:
                return result["access_token"]
            raise Exception(f"Error obtaining token: {result.get('error_description') or result}")

        access_token = _get_token(ms_client_id, ms_client_secret, ms_tenant_id)

        # Adjuntos inline para Graph
        attachments: list[dict[str, Any]] = []
        for img in inline_images:
            data: bytes = img["data"]
            filename = img.get("filename", "image.png")
            content_type = img.get("content_type", "image/png")
            cid = img.get("cid")

            att: dict[str, Any] = {
                "@odata.type": "#microsoft.graph.fileAttachment",
                "name": filename,
                "contentType": content_type,
                "contentBytes": base64.b64encode(data).decode("ascii"),
            }
            if cid:
                att["isInline"] = True
                att["contentId"] = cid
            attachments.append(att)

        payload: dict[str, Any] = {
            "message": {
                "subject": subject,
                "body": {
                    "contentType": "HTML",
                    "content": html_content,
                },
                "toRecipients": [{"emailAddress": {"address": email_to}}],
            },
            "saveToSentItems": "false",
        }

        if attachments:
            payload["message"]["attachments"] = attachments

        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        }

        response = requests.post(
            f"https://graph.microsoft.com/v1.0/users/{emails_from_email}/sendMail",
            headers=headers,
            json=payload,
            timeout=_email_http_timeout_seconds(),
        )

        if response.status_code >= 400:
            logger.error(
                f"[UTILS]: ❌ Error enviando correo con Graph API: "
                f"{response.status_code} - {response.text}"
            )
            raise Exception(f"Graph API error {response.status_code}: {response.text}")

        logger.info("[UTILS]: ✅ Correo enviado correctamente vía Graph API")

    elif smtp_host and emails_from_email:
        logger.info("[UTILS]: ✉️ Enviando correo vía SMTP clásico")

        message = emails.Message(
            subject=subject,
            html=html_content,
            mail_from=(emails_from_name, emails_from_email),
        )

        # Adjuntar imágenes inline (o adjuntos) en SMTP
        for img in inline_images:
            data: bytes = img["data"]
            filename = img.get("filename", "image.png")
            content_type = img.get("content_type", "image/png")
            cid = img.get("cid")

            headers: dict[str, str] = {}
            disposition = "attachment"
            if cid:
                headers["Content-ID"] = f"<{cid}>"
                disposition = "inline"

            message.attach(
                data=data,
                filename=filename,
                content_type=content_type,
                disposition=disposition,
                headers=headers or None,
            )

        smtp_options = {
            "host": smtp_host,
            "port": smtp_port,
            "tls": smtp_tls,
            "ssl": smtp_ssl,
            "timeout": _smtp_timeout_seconds(),
        }
        if smtp_user:
            smtp_options["user"] = smtp_user
        if smtp_password:
            smtp_options["password"] = smtp_password

        response = message.send(to=email_to, smtp=smtp_options)

        if not response.success:
            logger.error(f"[UTILS]: ❌ Error enviando correo vía SMTP: {response.error}")
            raise Exception(f"SMTP send error: {response.error}")

        logger.info("[UTILS]: ✅ Correo enviado correctamente vía SMTP")
    else:
        raise Exception(
            "[UTILS]: ❌ No hay configuración válida para enviar correos: "
            "falta SMTP o credenciales Graph API"
        )


def generate_new_service_email(email_to: str, texto_servicio: str) -> EmailData:
    subject = "SOLICITUD DE SERVICIO"
    html_content = render_email_template(
        template_name="alta_servicio.html",
        context={
            "texto_servicio": texto_servicio,
        },
    )
    return EmailData(html_content=html_content, subject=subject)


def generate_test_email(email_to: str) -> EmailData:
    project_name = settings.PROJECT_NAME
    subject = f"{project_name} - Test email"
    html_content = render_email_template(
        template_name="test_email.html",
        context={"project_name": settings.PROJECT_NAME, "email": email_to},
    )
    return EmailData(html_content=html_content, subject=subject)


def generate_reset_password_email(
    email_to: str, email: str, token: str, dominio: str
) -> EmailData:
    project_name = settings.PROJECT_NAME
    subject = f"{project_name} -{dominio} - Recuperación de contraseña {email}"
    link = f"{settings.FRONTEND_HOST}/{dominio}/reset-password?token={token}"
    html_content = render_email_template(
        template_name="reset_password.html",
        context={
            "project_name": settings.PROJECT_NAME,
            "username": email,
            "email": email_to,
            "valid_hours": settings.EMAIL_RESET_TOKEN_EXPIRE_HOURS,
            "link": link,
        },
    )
    return EmailData(html_content=html_content, subject=subject)


def generate_new_account_email(
    email_to: str, username: str, password: str, dominio
) -> EmailData:
    project_name = settings.PROJECT_NAME
    subject = f"{project_name} -{dominio} - Nuevo usuario: {username}"
    html_content = render_email_template(
        template_name="new_account.html",
        context={
            "project_name": settings.PROJECT_NAME,
            "username": username,
            "password": password,
            "email": email_to,
            "link": f"{settings.FRONTEND_HOST}/{dominio}/",
        },
    )
    return EmailData(html_content=html_content, subject=subject)


def generate_password_reset_token(email: str) -> str:
    delta = timedelta(hours=settings.EMAIL_RESET_TOKEN_EXPIRE_HOURS)
    now = datetime.now(timezone.utc)
    expires = now + delta
    exp = expires.timestamp()
    encoded_jwt = jwt.encode(
        {"exp": exp, "nbf": now, "sub": email},
        settings.SECRET_KEY,
        algorithm=security.ALGORITHM,
    )
    return encoded_jwt


def verify_password_reset_token(token: str) -> str | None:
    try:
        decoded_token = jwt.decode(
            token, settings.SECRET_KEY, algorithms=[security.ALGORITHM]
        )
        return str(decoded_token["sub"])
    except InvalidTokenError:
        return None
