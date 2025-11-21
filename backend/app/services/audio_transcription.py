# app/services/audio_transcription.py

import requests

from app.models import Empresa
from app.services.meta_service import download_whatsapp_media
from app.core.config import settings
from app.utils.logger import logger


def transcribir_audio_whatsapp(*, empresa: Empresa, media_id: str) -> str:
    """
    Descarga un audio de WhatsApp y lo envía al servicio de transcripción.

    En modo Azure OpenAI Whisper:
      - TRANSCRIPTION_API_URL debe ser algo tipo:
        https://<recurso>.openai.azure.com/openai/deployments/<tu-deployment>/audio/transcriptions?api-version=2024-02-01

      - TRANSCRIPTION_API_KEY es la API key del recurso de Azure OpenAI.
    """
    # 1) Descargar el audio desde la API de Meta
    audio_bytes, content_type = download_whatsapp_media(
        empresa=empresa,
        media_id=media_id,
    )

    url = getattr(settings, "TRANSCRIPTION_API_URL", None)
    if not url:
        raise RuntimeError("Servicio de transcripción no configurado (TRANSCRIPTION_API_URL)")

    # --- Caso Azure OpenAI Whisper ---
    # Petición tipo:
    #   POST {endpoint}/openai/deployments/{deployment}/audio/transcriptions?api-version=2024-02-01
    #   Headers: api-key: <clave>
    #   Body: multipart/form-data -> file=@audio
    #
    # Docs oficiales: Whisper quickstart en Azure :contentReference[oaicite:0]{index=0}
    api_key = getattr(settings, "TRANSCRIPTION_API_KEY", None)
    if not api_key:
        raise RuntimeError("Falta TRANSCRIPTION_API_KEY para Azure OpenAI")

    headers = {
        "api-key": api_key,
        # Accept opcional, pero ayuda:
        "Accept": "application/json",
    }

    files = {
        # nombre de fichero “de pega”, extensión da igual mientras encaje con el tipo
        "file": ("audio.ogg", audio_bytes, content_type or "audio/ogg"),
    }

    logger.info(
        "[TRANSCRIPTION] Enviando audio a Azure OpenAI Whisper: url=%s bytes=%s content_type=%s",
        url,
        len(audio_bytes),
        content_type,
    )

    resp = requests.post(
        url,
        headers=headers,
        files=files,
        timeout=120,
    )
    resp.raise_for_status()

    payload = resp.json()
    # Azure Whisper devuelve el texto en el campo 'text'
    text = payload.get("text") or payload.get("transcription")
    if not text:
        raise RuntimeError(f"Respuesta de transcripción sin texto: {payload}")

    return text.strip()
