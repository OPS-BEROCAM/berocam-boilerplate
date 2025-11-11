from app.core.config import settings
import requests
from app.models import Empresa
from app.utils.logger import logger

def _meta_headers(token: str) -> dict:
    return {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }


def _wa_endpoint(empresa: Empresa) -> str:
    return f"{settings.META_API_BASE_URL}/{empresa.whatsapp_phone_number_id}/messages"


# Envío de texto vía Meta (WhatsApp, Messenger, Instagram)
def send_meta_message(empresa: Empresa, canal: str, to: str, message: str):
    """
    Envía un mensaje a través de la Graph API de Meta (WhatsApp, Messenger o Instagram).
    Los tokens e IDs se obtienen del modelo Empresa y la URL base de la configuración.
    """
    if canal == "whatsapp":
        if not empresa.whatsapp_phone_number_id or not empresa.whatsapp_access_token:
            raise ValueError("Empresa no tiene configurado WhatsApp (phone_number_id / access_token)")
        endpoint = _wa_endpoint(empresa)
        logger.info(f"[META SERVICE] Enviando mensaje a WhatsApp: {endpoint}")
        token = empresa.whatsapp_access_token
        product = "whatsapp"

    elif canal == "messenger":
        if not empresa.facebook_access_token:
            raise ValueError("Empresa no tiene configurado Facebook (access_token)")
        endpoint = f"{settings.META_API_BASE_URL}/me/messages"
        token = empresa.facebook_access_token
        product = "messenger"

    elif canal == "instagram":
        if not empresa.instagram_account_id or not empresa.instagram_access_token:
            raise ValueError("Empresa no tiene configurado Instagram (account_id / access_token)")
        endpoint = f"{settings.META_API_BASE_URL}/{empresa.instagram_account_id}/messages"
        token = empresa.instagram_access_token
        product = "instagram"

    else:
        raise ValueError(f"Canal no soportado: {canal}")

    payload = {
        "messaging_product": product,
        "to": to,
        "text": {"body": message},
    }
    logger.info(f"[META SERVICE] Payload para enviar: {payload}")
    response = requests.post(endpoint, headers=_meta_headers(token), json=payload)
    if response.status_code >= 300:
        raise Exception(f"Error enviando mensaje a {canal}: {response.status_code} {response.text}")

    return response.json()


def send_whatsapp_template(
    *,
    empresa: Empresa,
    to: str,
    template_name: str,
    language_code: str,
    body_params: list[str],
):
    """
    Envío de mensaje usando PLANTILLA de WhatsApp (BODY con placeholders).
    La plantilla debe existir en Business Manager y estar APROBADA.
    """
    if not empresa.whatsapp_phone_number_id or not empresa.whatsapp_access_token:
        raise ValueError("Empresa no tiene configurado WhatsApp (phone_number_id / access_token)")

    endpoint = _wa_endpoint(empresa)
    token = empresa.whatsapp_access_token

    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "template",
        "template": {
            "name": template_name,
            "language": {"code": language_code},
            "components": [
                {
                    "type": "body",
                    "parameters": [
                        {"type": "text", "text": v} for v in body_params
                    ],
                }
            ],
        },
    }

    r = requests.post(endpoint, headers=_meta_headers(token), json=payload)
    if r.status_code >= 300:
        raise Exception(f"Error enviando plantilla WhatsApp: {r.status_code} {r.text}")
    return r.json()


def send_whatsapp_order_confirmation(
    *,
    empresa: Empresa,
    to: str,
    nombre: str,
    scheduled_at: str,
    confirm_url: str,
    cancel_url: str,
):
    """
    Envía una NOTIFICACIÓN DE CONFIRMACIÓN DE ORDEN por WhatsApp usando plantilla.

    Usa los campos por empresa:
      - empresa.whatsapp_template_confirm_name
      - empresa.whatsapp_template_confirm_lang

    Los enlaces (confirm / cancel) los recibe ya construidos desde el backend,
    y pueden variar por entorno y dominio sin tocar la plantilla.
    """
    if not empresa.whatsapp_template_confirm_name or not empresa.whatsapp_access_token:
        raise ValueError(
            "Empresa no tiene configurada la plantilla WhatsApp de confirmación "
            "(whatsapp_template_confirm_name / whatsapp_access_token)"
        )

    template_name = empresa.whatsapp_template_confirm_name or "orden_confirmacion_es"
    template_lang = empresa.whatsapp_template_confirm_lang or "es"

    return send_whatsapp_template(
        empresa=empresa,
        to=to,
        template_name=template_name,
        language_code=template_lang,
        body_params=[nombre or "", scheduled_at or "", confirm_url or "", cancel_url or ""],
    )

def send_access_qr_whatsapp(
    *,
    empresa: Empresa,
    to: str,
    message: str,
    image_url: str | None = None,
) -> dict:
    """
    Envía un mensaje de texto por WhatsApp con el detalle del acceso
    y opcionalmente una imagen (QR) mediante link público.
    """
    if not empresa.whatsapp_phone_number_id or not empresa.whatsapp_access_token:
        raise ValueError("Empresa no tiene configurado WhatsApp (phone_number_id / access_token)")

    endpoint = _wa_endpoint(empresa)
    headers = _meta_headers(empresa.whatsapp_access_token)

    # 1) Enviamos el texto
    payload_text = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "text",
        "text": {"body": message},
    }
    logger.info(f"[META SERVICE] Enviando acceso (texto) por WhatsApp: {payload_text}")
    resp_text = requests.post(endpoint, headers=headers, json=payload_text)
    if resp_text.status_code >= 300:
        raise Exception(f"Error enviando acceso (texto) por WhatsApp: {resp_text.status_code} {resp_text.text}")

    resp_image = None

    # 2) Opcional: enviamos la imagen del QR
    if image_url:
        payload_img = {
            "messaging_product": "whatsapp",
            "to": to,
            "type": "image",
            "image": {"link": image_url},
        }
        logger.info(f"[META SERVICE] Enviando acceso (imagen QR) por WhatsApp: {payload_img}")
        resp_image = requests.post(endpoint, headers=headers, json=payload_img)
        if resp_image.status_code >= 300:
            raise Exception(f"Error enviando imagen QR por WhatsApp: {resp_image.status_code} {resp_image.text}")

    return {
        "text": resp_text.json(),
        "image": resp_image.json() if resp_image is not None else None,
    }
