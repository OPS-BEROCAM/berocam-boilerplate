from typing import Optional, Dict, List
from urllib.parse import urlsplit
import json
import re

from app.core.config import settings
import requests
from app.models import Empresa
from app.utils.logger import logger
try:
    # Prefer in-package renderer
    from app.utils.whatsapp_renderer import render_whatsapp
except ModuleNotFoundError:
    # Fallback for environments where backend isn't on PYTHONPATH
    from whatsapp_renderer import render_whatsapp


def     _meta_headers(token: str) -> dict:
    return {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json; charset=utf-8",
    }


def _wa_endpoint(empresa: Empresa) -> str:
    return f"{settings.META_API_BASE_URL}/{empresa.whatsapp_phone_number_id}/messages"


def _meta_timeout_seconds() -> float:
    try:
        return max(float(getattr(settings, "META_HTTP_TIMEOUT_SECONDS", 20)), 1.0)
    except Exception:
        return 20.0

def _resolve_meta_token(*, empresa: Empresa, canal: str) -> Optional[str]:
    local_token = getattr(settings, "TOKEN_LOCAL", None)
    if local_token:
        return local_token
    if canal == "whatsapp":
        return empresa.whatsapp_access_token
    if canal == "messenger":
        return empresa.facebook_access_token
    if canal == "instagram":
        return empresa.instagram_access_token
    return None


def _normalize_template_lang_code(raw: Optional[str], default: str = "es") -> str:
    value = str(raw or "").strip()
    if not value:
        return default
    value = value.replace("_", "-")
    base = value.split("-", 1)[0].strip().lower()
    return base or default


# ----------------------------- Helpers cURL (logs) -----------------------------

def _redact_token(tok: str) -> str:
    try:
        show_full = bool(getattr(settings, "DEBUG_LOG_FULL_TOKENS", False))
    except Exception:
        show_full = False
    if show_full:
        return tok
    if not tok:
        return "****"
    if len(tok) <= 18:
        return tok[:4] + "…"
    return tok[:12] + "…" + tok[-6:]


def _escape_single_quotes(s: str) -> str:
    """
    Para meter JSON dentro de comillas simples en bash:
    foo'bar -> 'foo'"'"'bar'
    """
    return (s or "").replace("'", "'\"'\"'")

_UNICODE_ESCAPE_RE = re.compile(r"(?:\\\\u[0-9a-fA-F]{4}|\\\\U[0-9a-fA-F]{8})")

def _maybe_decode_unicode_escapes(text: str) -> str:
    """
    Si el texto contiene secuencias escapadas tipo \\uXXXX, las decodifica.
    Útil cuando el mensaje viene ya escapado (p.ej. cirílico como \\u041f...).
    """
    if not text or not _UNICODE_ESCAPE_RE.search(text):
        return text
    try:
        decoded = text.encode("utf-8").decode("unicode_escape")
    except Exception:
        return text
    if _UNICODE_ESCAPE_RE.search(decoded):
        try:
            decoded2 = decoded.encode("utf-8").decode("unicode_escape")
            decoded = decoded2
        except Exception:
            pass
    return decoded


def _format_curl_messages(url: str, token: str, json_payload: dict) -> str:
    pretty = json.dumps(json_payload, ensure_ascii=False, separators=(",", ":"))
    pretty = _escape_single_quotes(pretty)
    tok = _redact_token(token)
    return (
        "curl -i -X POST "
        f"{url!s} "
        f"-H 'Authorization: Bearer {tok}' "
        "-H 'Content-Type: application/json' "
        f"-d '{pretty}'"
    )


# ----------------------------- Envíos básicos -----------------------------

def send_meta_message(empresa: Empresa, canal: str, to: str, message: str):
    """
    Envía un mensaje a través de la Graph API de Meta (WhatsApp, Messenger o Instagram).
    Los tokens e IDs se obtienen del modelo Empresa, salvo que exista token_local,
    en cuyo caso se prioriza ese token.
    """
    if canal == "whatsapp":
        endpoint = _wa_endpoint(empresa)
        if not empresa.whatsapp_phone_number_id:
            raise ValueError("Empresa no tiene configurado WhatsApp (phone_number_id)")
        token = _resolve_meta_token(empresa=empresa, canal="whatsapp")
        if not token:
            raise ValueError("Empresa no tiene configurado WhatsApp (access_token / token_local)")
        product = "whatsapp"

    elif canal == "messenger":
        endpoint = f"{settings.META_API_BASE_URL}/me/messages"
        token = _resolve_meta_token(empresa=empresa, canal="messenger")
        if not token:
            raise ValueError("Empresa no tiene configurado Facebook (access_token / token_local)")
        product = "messenger"

    elif canal == "instagram":
        endpoint = f"{settings.META_API_BASE_URL}/{empresa.instagram_account_id}/messages"
        if not empresa.instagram_account_id:
            raise ValueError("Empresa no tiene configurado Instagram (account_id)")
        token = _resolve_meta_token(empresa=empresa, canal="instagram")
        if not token:
            raise ValueError("Empresa no tiene configurado Instagram (access_token / token_local)")
        product = "instagram"

    else:
        raise ValueError(f"Canal no soportado: {canal}")

    # Decodifica escapes Unicode si el texto llegó escapado
    message = _maybe_decode_unicode_escapes(message or "")

    if canal == "whatsapp":
        parts = render_whatsapp(message or "")
        responses: List[dict] = []
        for idx, part in enumerate(parts, start=1):
            payload = {
                "messaging_product": product,
                "to": to,
                "text": {"body": part},
            }
            curl = _format_curl_messages(endpoint, token, payload)
            logger.info("[META SERVICE] cURL /messages (texto %s/%s): %s", idx, len(parts), curl)
            logger.info(f"[META SERVICE] Payload para enviar: {payload}")
            response = requests.post(
                endpoint,
                headers=_meta_headers(token),
                json=payload,
                timeout=_meta_timeout_seconds(),
            )
            if response.status_code >= 300:
                raise Exception(
                    f"Error enviando mensaje a {canal} (parte {idx}/{len(parts)}): "
                    f"{response.status_code} {response.text}"
                )
            responses.append(response.json())
        return responses[0] if len(responses) == 1 else responses

    payload = {
        "messaging_product": product,
        "to": to,
        "text": {"body": message},
    }

    logger.info(f"[META SERVICE] Payload para enviar: {payload}")
    response = requests.post(
        endpoint,
        headers=_meta_headers(token),
        json=payload,
        timeout=_meta_timeout_seconds(),
    )
    if response.status_code >= 300:
        raise Exception(f"Error enviando mensaje a {canal}: {response.status_code} {response.text}")

    return response.json()


def send_whatsapp_read_and_typing(
    *,
    empresa: Empresa,
    message_id: str,
    to: Optional[str] = None,
) -> dict:
    """
    Marca un mensaje ENTRANTE de WhatsApp como 'read' y, si la API lo permite,
    activa el typing indicator para ese chat.

    - Usa los datos de la Empresa:
        - empresa.whatsapp_phone_number_id
        - empresa.whatsapp_access_token (salvo token_local)
    """
    endpoint = _wa_endpoint(empresa)
    if not empresa.whatsapp_phone_number_id:
        raise ValueError("Empresa no tiene configurado WhatsApp (phone_number_id)")
    token = _resolve_meta_token(empresa=empresa, canal="whatsapp")
    if not token:
        raise ValueError("Empresa no tiene configurado WhatsApp (access_token / token_local)")

    payload = {
        "messaging_product": "whatsapp",
        "status": "read",
        "message_id": message_id,
        # Campo según la documentación reciente / SDKs de Cloud API.
        "typing_indicator": {
            "type": "text",
        },
    }

    curl = _format_curl_messages(endpoint, token, payload)
    logger.info("[META SERVICE] cURL /messages (status+typing): %s", curl)

    logger.info(
        "[META SERVICE] Enviando read+typing para wamid=%s to=%s phone_number_id=%s",
        message_id,
        to,
        empresa.whatsapp_phone_number_id,
    )

    r = requests.post(
        endpoint,
        headers=_meta_headers(token),
        json=payload,
        timeout=_meta_timeout_seconds(),
    )
    logger.info(
        "[META SERVICE] Respuesta /messages (status+typing) -> status=%s body=%s",
        r.status_code,
        r.text,
    )
    if r.status_code >= 300:
        raise Exception(
            f"Error enviando read+typing WhatsApp: {r.status_code} {r.text}"
        )
    return r.json()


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
    endpoint = _wa_endpoint(empresa)
    if not empresa.whatsapp_phone_number_id:
        raise ValueError("Empresa no tiene configurado WhatsApp (phone_number_id)")
    token = _resolve_meta_token(empresa=empresa, canal="whatsapp")
    if not token:
        raise ValueError("Empresa no tiene configurado WhatsApp (access_token / token_local)")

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

    # Log cURL
    curl = _format_curl_messages(endpoint, token, payload)
    logger.info("[META SERVICE] cURL /messages (template-body): %s", curl)

    r = requests.post(
        endpoint,
        headers=_meta_headers(token),
        json=payload,
        timeout=_meta_timeout_seconds(),
    )
    if r.status_code >= 300:
        raise Exception(f"Error enviando plantilla WhatsApp: {r.status_code} {r.text}")
    return r.json()


# ----------------------------- Botones URL dinámicos (orden) -----------------------------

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

    Campos por empresa:
      - empresa.whatsapp_template_confirm_name  (ej. 'orden_confirmacion')
      - empresa.whatsapp_template_confirm_lang  (ej. 'es')

    Body (3 variables): [nombre, order_number, scheduled_at]
    Botones (2): CTA 'Visitar sitio' con URL DINÁMICA (mandamos solo el sufijo).
    """
    if not empresa.whatsapp_template_confirm_name:
        raise ValueError(
            "Empresa no tiene configurada la plantilla WhatsApp de confirmación "
            "(whatsapp_template_confirm_name)"
        )

    template_name = empresa.whatsapp_template_confirm_name or "orden_confirmacion"
    template_lang = empresa.whatsapp_template_confirm_lang or "es"

    endpoint = _wa_endpoint(empresa)
    token = _resolve_meta_token(empresa=empresa, canal="whatsapp")
    if not token:
        raise ValueError("Empresa no tiene configurado WhatsApp (access_token / token_local)")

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

    # Log cURL
    curl = _format_curl_messages(endpoint, token, payload)
    logger.debug("[META SERVICE] cURL /messages (template+buttons): %s", curl)

    r = requests.post(
        endpoint,
        headers=_meta_headers(token),
        json=payload,
        timeout=_meta_timeout_seconds(),
    )
    if r.status_code >= 300:
        raise Exception(f"Error enviando plantilla WhatsApp: {r.status_code} {r.text}")
    return r.json()


# ----------------------------- Accesos (QR solo LINK público) -----------------------------

def send_access_qr_whatsapp(
    *,
    empresa: Empresa,
    to: str,
    message: str,
    template_params: Optional[Dict[str, str]] = None,
    language_code: Optional[str] = None,
    image_link: Optional[str] = None,  # LINK público de tu /media/file/...
) -> dict:
    """
    Envía un mensaje de WhatsApp con el detalle del acceso **usando exclusivamente el LINK público del QR**.

    Prioridad:
      1) Si la empresa tiene plantilla de ACCESO (name/lang) y se han pasado template_params:
         - Enviar por plantilla.
         - Si viene image_link → incluir HEADER imagen con {"link": image_link}.
         - Si NO viene image_link → enviar la plantilla SIN header.
      2) Fallback si falla la plantilla o no hay plantilla:
         - Si hay image_link → enviar mensaje tipo 'image' con {"link": image_link, "caption": message}.
         - Si no hay image_link → enviar mensaje tipo 'text' con el 'message'.
    """
    endpoint = _wa_endpoint(empresa)
    if not empresa.whatsapp_phone_number_id:
        raise ValueError("Empresa no tiene configurado WhatsApp (phone_number_id)")
    token = _resolve_meta_token(empresa=empresa, canal="whatsapp")
    if not token:
        raise ValueError("Empresa no tiene configurado WhatsApp (access_token / token_local)")

    tpl_name = getattr(empresa, "whatsapp_template_access_name", None)
    tpl_lang = _normalize_template_lang_code(
        language_code
        or getattr(empresa, "whatsapp_template_access_lang", None)
        or getattr(empresa, "default_language", None)
        or "es"
    )

    logger.info(
        "[META SERVICE] Envío ACCESO a %s (tpl=%s/%s, image_link=%s)",
        to, tpl_name or "-", tpl_lang, bool(image_link)
    )

    # ---------- 1) Intento por PLANTILLA ----------
    if tpl_name and template_params is not None:
        # Orden estricto de placeholders del cuerpo
        order_keys: List[str] = [
            "edificio", "nombre", "documento", "telefono", "email",
            "entrada", "salida", "acompanantes", "matricula",
        ]
        body_params = [{"type": "text", "text": str(template_params.get(k, ""))} for k in order_keys]

        components: List[dict] = []
        if image_link:
            components.append({"type": "header", "parameters": [{"type": "image", "image": {"link": image_link}}]})
            logger.info("[META SERVICE] Header de template con image_link: %s", image_link)

        components.append({"type": "body", "parameters": body_params})

        payload_tpl = {
            "messaging_product": "whatsapp",
            "to": to,
            "type": "template",
            "template": {
                "name": tpl_name,
                "language": {"code": tpl_lang},
                "components": components,
            },
        }

        # Log cURL
        curl = _format_curl_messages(endpoint, token, payload_tpl)
        logger.info("[META SERVICE] cURL /messages (template acceso%s): %s",
                    " + header" if image_link else " sin header", curl)

        logger.info(f"[META SERVICE] Enviando template ACCESO ({'con' if image_link else 'sin'} header) {tpl_name}/{tpl_lang}")
        r = requests.post(
            endpoint,
            headers=_meta_headers(token),
            json=payload_tpl,
            timeout=_meta_timeout_seconds(),
        )
        logger.info(
            "[META SERVICE] Respuesta TEMPLATE(ACCESO) -> status=%s body=%s",
            r.status_code, r.text
        )
        if r.status_code < 300:
            return r.json()
        logger.warning("[META SERVICE] Error template acceso (%s): %s", r.status_code, r.text)
        # caerá al fallback

    # ---------- 2) Fallback solo link / texto ----------
    if image_link:
        payload = {
            "messaging_product": "whatsapp",
            "to": to,
            "type": "image",
            "image": {
                "link": image_link,
                "caption": message,
            },
        }
    else:
        payload = {
            "messaging_product": "whatsapp",
            "to": to,
            "type": "text",
            "text": {"body": message},
        }

    # Log cURL del fallback
    curl = _format_curl_messages(endpoint, token, payload)
    logger.info("[META SERVICE] cURL /messages (fallback %s): %s", payload.get("type"), curl)

    logger.info(f"[META SERVICE] Enviando acceso por WhatsApp (fallback): {payload.get('type')}")
    response = requests.post(
        endpoint,
        headers=_meta_headers(token),
        json=payload,
        timeout=_meta_timeout_seconds(),
    )
    logger.info(
        "[META SERVICE] Respuesta /messages (fallback) -> status=%s body=%s",
        response.status_code, response.text
    )
    if response.status_code >= 300:
        raise Exception(f"Error enviando acceso por WhatsApp: {response.status_code} {response.text}")
    return response.json()


# ----------------------------- Descarga de media WhatsApp -----------------------------

def download_whatsapp_media(*, empresa: Empresa, media_id: str) -> tuple[bytes, str]:
    """
    Descarga un fichero de media de la WhatsApp Cloud API.

    Flujo:
      1) GET https://graph.facebook.com/vXX.0/{media_id}  -> devuelve JSON con 'url'.
      2) GET {url} con el mismo Bearer token               -> devuelve el binario.

    Devuelve:
        (contenido_bytes, content_type)
    """
    token = _resolve_meta_token(empresa=empresa, canal="whatsapp")
    if not token:
        raise ValueError("Empresa no tiene configurado WhatsApp (access_token / token_local)")

    # 1) Resolver la URL del media
    meta_url = f"{settings.META_API_BASE_URL}/{media_id}"
    logger.info("[META SERVICE] Resolviendo media WhatsApp: %s", meta_url)

    r = requests.get(
        meta_url,
        headers={"Authorization": f"Bearer {token}"},
        timeout=30,
    )
    r.raise_for_status()
    data = r.json()
    media_url = data.get("url")
    if not media_url:
        raise RuntimeError(f"WhatsApp media sin URL: {data}")

    # 2) Descargar el binario del media
    logger.info("[META SERVICE] Descargando media WhatsApp desde URL firmada")
    r2 = requests.get(
        media_url,
        headers={"Authorization": f"Bearer {token}"},
        timeout=60,
    )
    r2.raise_for_status()

    content_type = r2.headers.get("Content-Type") or "application/octet-stream"
    return r2.content, content_type
