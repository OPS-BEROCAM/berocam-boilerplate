from typing import Optional, Dict, List
from urllib.parse import urlsplit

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


def _as_button_param(url: str) -> str:
    """
    Devuelve solo el 'sufijo' (path + query + fragment), para plantillas con
    botón CTA 'URL dinámica'. Ej.: https://dominio.com/a/b?x=1 -> /a/b?x=1
    """
    try:
        u = urlsplit(url)
        suffix = u.path or "/"
        if u.query:
            suffix += f"?{u.query}"
        if u.fragment:
            suffix += f"#{u.fragment}"
        return suffix
    except Exception:
        # Si algo falla, devolvemos tal cual (mejor que romper)
        return url


def send_whatsapp_order_confirmation(
    *,
    empresa: Empresa,
    to: str,
    nombre: str,
    order_number: str,
    scheduled_at: str,
    confirm_url: str,
    cancel_url: str,
):
    """
    Envía una NOTIFICACIÓN DE CONFIRMACIÓN DE ORDEN por WhatsApp usando plantilla con botones.

    Usa los campos por empresa:
      - empresa.whatsapp_template_confirm_name  (ej. 'orden_confirmacion')
      - empresa.whatsapp_template_confirm_lang  (ej. 'es')

    Body (3 variables): [nombre, order_number, scheduled_at]
    Botones (2): CTA 'Visitar sitio' con URL DINÁMICA (mandamos solo el sufijo).
    """
    if not empresa.whatsapp_template_confirm_name or not empresa.whatsapp_access_token:
        raise ValueError(
            "Empresa no tiene configurada la plantilla WhatsApp de confirmación "
            "(whatsapp_template_confirm_name / whatsapp_access_token)"
        )

    template_name = empresa.whatsapp_template_confirm_name or "orden_confirmacion"
    template_lang = empresa.whatsapp_template_confirm_lang or "es"

    endpoint = _wa_endpoint(empresa)
    token = empresa.whatsapp_access_token

    confirm_param = _as_button_param(confirm_url or "")
    cancel_param = _as_button_param(cancel_url or "")

    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "template",
        "template": {
            "name": template_name,
            "language": {"code": template_lang},
            "components": [
                {
                    "type": "body",
                    "parameters": [
                        {"type": "text", "text": nombre or ""},
                        {"type": "text", "text": order_number or ""},
                        {"type": "text", "text": scheduled_at or ""},
                    ],
                },
                {
                    "type": "button",
                    "sub_type": "url",
                    "index": "0",
                    "parameters": [{"type": "text", "text": confirm_param}],
                },
                {
                    "type": "button",
                    "sub_type": "url",
                    "index": "1",
                    "parameters": [{"type": "text", "text": cancel_param}],
                },
            ],
        },
    }

    r = requests.post(endpoint, headers=_meta_headers(token), json=payload)
    if r.status_code >= 300:
        raise Exception(f"Error enviando plantilla WhatsApp: {r.status_code} {r.text}")
    return r.json()


def _wa_media_endpoint(empresa: Empresa) -> str:
    return f"{settings.META_API_BASE_URL}/{empresa.whatsapp_phone_number_id}/media"


def send_access_qr_whatsapp(
    *,
    empresa: Empresa,
    to: str,
    message: str,
    image_bytes: Optional[bytes] = None,
    template_params: Optional[Dict[str, str]] = None,
) -> dict:
    """
    Envía un mensaje de WhatsApp con el detalle del acceso.
    Prioridad:
      1) Si la empresa tiene plantilla de ACCESO (name/lang) y se han pasado template_params:
         - Intentar enviar por plantilla.
         - Si hay image_bytes, primero probar con HEADER imagen; si falla, reintentar sin HEADER.
      2) Fallback: si no hay plantilla o falla, enviar como imagen+caption (si hay image_bytes)
         o como texto plano.
    """
    if not empresa.whatsapp_phone_number_id or not empresa.whatsapp_access_token:
        raise ValueError("Empresa no tiene configurado WhatsApp (phone_number_id / access_token)")

    endpoint = _wa_endpoint(empresa)
    token = empresa.whatsapp_access_token

    tpl_name = getattr(empresa, "whatsapp_template_access_name", None)
    tpl_lang = getattr(empresa, "whatsapp_template_access_lang", None) or "es"

    # ---------- 1) Intento por PLANTILLA (si está configurada) ----------
    if tpl_name and template_params is not None:
        # Orden estricto de placeholders del cuerpo
        order_keys: List[str] = [
            "edificio", "nombre", "documento", "telefono", "email",
            "entrada", "salida", "acompanantes", "matricula",
        ]
        body_params = [{"type": "text", "text": str(template_params.get(k, ""))} for k in order_keys]

        # (a) Si tenemos QR, probamos plantilla con HEADER imagen
        if image_bytes:
            try:
                # Subir media
                media_endpoint = _wa_media_endpoint(empresa)
                files = {"file": ("qr-acceso.png", image_bytes, "image/png")}
                data = {"messaging_product": "whatsapp"}
                logger.info(f"[META SERVICE] Subiendo imagen QR a WhatsApp: {media_endpoint}")
                media_resp = requests.post(
                    media_endpoint,
                    headers={"Authorization": f"Bearer {token}"},
                    files=files,
                    data=data,
                )
                media_resp.raise_for_status()
                media_id = media_resp.json().get("id")
                if not media_id:
                    raise RuntimeError("Respuesta de media API sin 'id'")

                payload_tpl_header = {
                    "messaging_product": "whatsapp",
                    "to": to,
                    "type": "template",
                    "template": {
                        "name": tpl_name,
                        "language": {"code": tpl_lang},
                        "components": [
                            {"type": "header", "parameters": [{"type": "image", "image": {"id": media_id}}]},
                            {"type": "body", "parameters": body_params},
                        ],
                    },
                }

                logger.info(f"[META SERVICE] Enviando template ACCESO con header ({tpl_name}/{tpl_lang})")
                r = requests.post(endpoint, headers=_meta_headers(token), json=payload_tpl_header)
                if r.status_code < 300:
                    return r.json()

                # Si falla (p.ej. la plantilla no tiene header), probamos SIN header
                logger.warning(
                    "[META SERVICE] Template con header rechazado (%s). Reintento sin header. Detalle: %s",
                    r.status_code, r.text
                )
            except Exception as e:
                logger.exception("[META SERVICE] Error preparando/enviando template con header. Reintento sin header. %s", e)

        # (b) Reintento SIN header (para plantillas que no tengan encabezado)
        try:
            payload_tpl_no_header = {
                "messaging_product": "whatsapp",
                "to": to,
                "type": "template",
                "template": {
                    "name": tpl_name,
                    "language": {"code": tpl_lang},
                    "components": [
                        {"type": "body", "parameters": body_params},
                    ],
                },
            }
            logger.info(f"[META SERVICE] Enviando template ACCESO sin header ({tpl_name}/{tpl_lang})")
            r = requests.post(endpoint, headers=_meta_headers(token), json=payload_tpl_no_header)
            if r.status_code < 300:
                return r.json()
            logger.warning("[META SERVICE] Error template acceso sin header (%s): %s", r.status_code, r.text)
            # caerá al fallback
        except Exception as e:
            logger.exception("[META SERVICE] Error enviando template acceso sin header. Fallback: %s", e)

    # ---------- 2) Fallback (tu comportamiento anterior) ----------
    if image_bytes:
        # Subir imagen y enviar como imagen con caption
        media_endpoint = _wa_media_endpoint(empresa)
        files = {"file": ("qr-acceso.png", image_bytes, "image/png")}
        data = {"messaging_product": "whatsapp"}
        logger.info(f"[META SERVICE] Subiendo imagen QR a WhatsApp (fallback): {media_endpoint}")
        media_resp = requests.post(
            media_endpoint,
            headers={"Authorization": f"Bearer {token}"},
            files=files,
            data=data,
        )
        if media_resp.status_code >= 300:
            raise Exception(f"Error subiendo imagen QR: {media_resp.status_code} {media_resp.text}")

        media_id = media_resp.json().get("id")
        if not media_id:
            raise Exception(f"Respuesta de media API sin 'id': {media_resp.text}")

        payload = {
            "messaging_product": "whatsapp",
            "to": to,
            "type": "image",
            "image": {
                "id": media_id,
                "caption": message,  # resumen como caption
            },
        }
    else:
        # Solo texto
        payload = {
            "messaging_product": "whatsapp",
            "to": to,
            "type": "text",
            "text": {"body": message},
        }

    logger.info(f"[META SERVICE] Enviando acceso por WhatsApp (fallback): {payload.get('type')}")
    response = requests.post(endpoint, headers=_meta_headers(token), json=payload)
    if response.status_code >= 300:
        raise Exception(f"Error enviando acceso por WhatsApp: {response.status_code} {response.text}")
    return response.json()
