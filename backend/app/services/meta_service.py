from app.core.config import settings
import requests
from app.models import Empresa

def send_meta_message(empresa: Empresa, canal: str, to: str, message: str):
    """
    Envía un mensaje a través de la Graph API de Meta (WhatsApp, Messenger o Instagram).
    Los tokens e IDs se obtienen del modelo Empresa y la URL base de la configuración.
    """
    if canal == "whatsapp":
        endpoint = f"{settings.META_API_BASE_URL}/{empresa.whatsapp_phone_number_id}/messages"
        print(f"Enviando mensaje a WhatsApp: {endpoint}")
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

    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    }

    payload = {
        "messaging_product": product,
        "to": to,
        "text": {"body": message}
    }
    print(f"Payload para enviar: {payload}")
    response = requests.post(endpoint, headers=headers, json=payload)
    if response.status_code != 200:
        raise Exception(f"Error enviando mensaje a {canal}: {response.text}")

    return response.json()
