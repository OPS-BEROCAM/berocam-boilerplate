import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any,Optional 
from app.utils.logger import logger
import emails  # type: ignore
import jwt
from jinja2 import Template
from jwt.exceptions import InvalidTokenError

from app.core import security
from app.core.config import settings

import requests
from email.utils import formataddr  
from msal import ConfidentialClientApplication
import base64


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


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
        authority=f"https://login.microsoftonline.com/{settings.MICROSOFT_TENANT_ID}"
    )
    result = app.acquire_token_for_client(scopes=["https://graph.microsoft.com/.default"])
    if "access_token" in result:
        return result["access_token"]
    raise Exception(f"Error obtaining token: {result.get('error_description') or result}")

def send_email(*, email_to: str, subject: str = "", html_content: str = "") -> None:
    logger.info(f"[UTILS]: Enviando correo a {email_to} con asunto '{subject}'")
    if (
        settings.MICROSOFT_CLIENT_ID and
        settings.MICROSOFT_CLIENT_SECRET and
        settings.MICROSOFT_TENANT_ID and
        settings.EMAILS_FROM_EMAIL
    ):
        logger.info("[UTILS]: ✉️ Enviando correo vía Microsoft Graph API")
        access_token = get_graph_token()

        payload = {
            "message": {
                "subject": subject,
                "body": {
                    "contentType": "HTML",
                    "content": html_content
                },
                "toRecipients": [{"emailAddress": {"address": email_to}}],
            },
            "saveToSentItems": "false"
        }

        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json"
        }

        response = requests.post(
            f"https://graph.microsoft.com/v1.0/users/{settings.EMAILS_FROM_EMAIL}/sendMail",
            headers=headers,
            json=payload
        )

        if response.status_code >= 400:
            logger.error(f"[UTILS]: ❌ Error enviando correo con Graph API: {response.status_code} - {response.text}")
            raise Exception(f"Graph API error {response.status_code}: {response.text}")

        logger.info("[UTILS]: ✅ Correo enviado correctamente vía Graph API")

    elif settings.SMTP_HOST and settings.EMAILS_FROM_EMAIL:
        logger.info("[UTILS]: ✉️ Enviando correo vía SMTP clásico")

        message = emails.Message(
            subject=subject,
            html=html_content,
            mail_from=(settings.EMAILS_FROM_NAME, settings.EMAILS_FROM_EMAIL),
        )

        smtp_options = {
            "host": settings.SMTP_HOST,
            "port": settings.SMTP_PORT,
            "tls": settings.SMTP_TLS,
            "ssl": settings.SMTP_SSL,
        }
        if settings.SMTP_USER:
            smtp_options["user"] = settings.SMTP_USER
        if settings.SMTP_PASSWORD:
            smtp_options["password"] = settings.SMTP_PASSWORD

        response = message.send(to=email_to, smtp=smtp_options)

        if not response.success:
            logger.error(f"[UTILS]: ❌ Error enviando correo vía SMTP: {response.error}")
            raise Exception(f"SMTP send error: {response.error}")

        logger.info("[UTILS]: ✅ Correo enviado correctamente vía SMTP")
    else:
        raise Exception("[UTILS]: ❌ No hay configuración válida para enviar correos: falta SMTP o credenciales Graph API")

def generate_new_service_email(email_to: str, texto_servicio: str) -> EmailData:
    subject = "SOLICITUD DE SERVICIO"
    html_content = render_email_template(
    template_name="alta_servicio.html",
    context={
            "texto_servicio": texto_servicio,
    }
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


def generate_reset_password_email(email_to: str, email: str, token: str, dominio: str) -> EmailData:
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
    email_to: str, username: str, password: str,dominio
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
            "link":  f"{settings.FRONTEND_HOST}/{dominio}/"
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
