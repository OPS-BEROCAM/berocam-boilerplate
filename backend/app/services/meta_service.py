from app.core.config import settings
import requests
from app.models import Empresa
from app.utils.logger import logger

def _meta_headers(token: str) -> dict:
    return {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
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
        endpoint = _wa_endpoint(empresa)
        logger.info(f"[META SERVICE] Enviando mensaje a WhatsApp: {endpoint}")
        token = empresa.whatsapp_access_token
        product = "whatsapp"

    elif canal == "messenger":
        endpoint = f"{settings.META_API_BASE_URL}/me/messages"
        token = empresa.facebook_access_token
        product = "messenger"

    elif canal == "instagram":
        endpoint = f"{settings.META_API_BASE_URL}/{empresa.instagram_account_id}/messages"
        token = empresa.instagram_access_token
        product = "instagram"

    else:
        raise ValueError(f"Canal no soportado: {canal}")

    payload = {
        "messaging_product": product,
        "to": to,
        "text": {"body": message}
    }
    logger.info(f"[META SERVICE] Payload para enviar: {payload}")
    response = requests.post(endpoint, headers=_meta_headers(token), json=payload)
    if response.status_code != 200:
        raise Exception(f"Error enviando mensaje a {canal}: {response.text}")

    return response.json()

def send_whatsapp_template(*, empresa: Empresa, to: str, template_name: str, language_code: str, body_params: list[str]):
    """
    Envío de mensaje usando PLANTILLA de WhatsApp (BODY con placeholders).
    La plantilla debe existir en Business Manager y estar APROBADA.
    """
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
                    "parameters": [{"type": "text", "text": v} for v in body_params]
                }
            ]
        }
    }
    r = requests.post(endpoint, headers=_meta_headers(token), json=payload)
    if r.status_code >= 300:
        raise Exception(f"Error enviando plantilla WhatsApp: {r.text}")
    return r.json()

def send_whatsapp_order_confirmation(*, empresa: Empresa, to: str, nombre: str, scheduled_at: str, confirm_url: str, cancel_url: str):
    """
    Plantilla de confirmación por empresa.
    Espera que la plantilla de la empresa tenga un BODY como:
      "Hola {{1}}. Tienes una orden pendiente de confirmar el {{2}}. ¿Puedes confirmar que te viene bien?
       Si, Confirmar: {{3}}
       No, Cancelar: {{4}}"
    """
    tpl = (empresa.whatsapp_template_confirm_name or "").strip()
    lang = (empresa.whatsapp_template_confirm_lang or "es").strip()
    if not tpl:
        raise RuntimeError("La empresa no tiene configurado whatsapp_template_confirm_name")

    return send_whatsapp_template(
        empresa=empresa,
        to=to,
        template_name=tpl,
        language_code=lang,
        body_params=[nombre or "", scheduled_at or "", confirm_url or "", cancel_url or ""],
    )