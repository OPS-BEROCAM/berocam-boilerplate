# app/services/audio_transcription.py

import os
import tempfile
from typing import Optional

from pydub import AudioSegment
import azure.cognitiveservices.speech as speechsdk

from app.models import Empresa
from app.services.meta_service import download_whatsapp_media
from app.core.config import settings
from app.utils.logger import logger


def _check_azure_env() -> None:
    """
    Verifica que tenemos configuradas las credenciales de Azure Speech.
    """
    if not settings.AZURE_SPEECH_KEY or not settings.AZURE_SPEECH_REGION:
        raise RuntimeError(
            "Faltan AZURE_SPEECH_KEY o AZURE_SPEECH_REGION en la configuración. "
            "Configúralas en el .env."
        )


def _convert_whatsapp_bytes_to_wav(audio_bytes: bytes, content_type: Optional[str]) -> str:
    """
    Convierte bytes de audio de WhatsApp (OGG/Opus normalmente) a WAV mono 16 kHz.
    Devuelve la ruta del fichero WAV temporal.
    """
    # Elegimos sufijo según el content-type (por si quieres depurar)
    suffix = ".ogg"
    if content_type:
        ct = content_type.split(";")[0].strip().lower()
        if "opus" in ct:
            suffix = ".opus"
        elif "ogg" in ct:
            suffix = ".ogg"

    # Fichero temporal de entrada (formato WhatsApp)
    in_fd, in_path = tempfile.mkstemp(suffix=suffix)
    os.close(in_fd)
    with open(in_path, "wb") as f:
        f.write(audio_bytes)

    # Fichero temporal de salida WAV
    out_fd, out_path = tempfile.mkstemp(suffix=".wav")
    os.close(out_fd)

    try:
        # Cargamos audio con pydub y normalizamos a mono 16kHz
        audio = AudioSegment.from_file(in_path)
        audio = audio.set_frame_rate(16000).set_channels(1)
        audio.export(out_path, format="wav")
    finally:
        # Limpieza del original (dejamos solo el WAV)
        try:
            os.remove(in_path)
        except OSError:
            logger.warning("[TRANSCRIPTION] No se pudo borrar el temporal de entrada: %s", in_path)

    return out_path


def _transcribe_wav_with_sdk(wav_path: str, language: str = "es-ES") -> str:
    """
    Transcribe un WAV usando Azure Speech SDK (recognize_once).
    """
    _check_azure_env()

    speech_config = speechsdk.SpeechConfig(
        subscription=settings.AZURE_SPEECH_KEY,
        region=settings.AZURE_SPEECH_REGION,
    )
    speech_config.speech_recognition_language = language

    audio_config = speechsdk.AudioConfig(filename=wav_path)
    recognizer = speechsdk.SpeechRecognizer(
        speech_config=speech_config,
        audio_config=audio_config,
    )

    logger.info("[TRANSCRIPTION] Enviando audio a Azure Speech...")
    result = recognizer.recognize_once()

    if result.reason == speechsdk.ResultReason.RecognizedSpeech:
        return result.text or ""

    if result.reason == speechsdk.ResultReason.NoMatch:
        raise RuntimeError(f"No se ha reconocido texto en el audio: {result.no_match_details}")

    if result.reason == speechsdk.ResultReason.Canceled:
        details = result.cancellation_details
        raise RuntimeError(f"Transcripción cancelada: {details.reason} - {details.error_details}")

    return ""


def transcribir_audio_whatsapp(*, empresa: Empresa, media_id: str, language: str = "es-ES") -> str:
    """
    Flujo completo:
      1) Descarga el audio de WhatsApp (media_id) vía Graph API.
      2) Convierte de OGG/Opus a WAV mono 16 kHz en un fichero temporal.
      3) Llama al SDK de Azure Speech para transcribirlo.
      4) Devuelve el texto reconocido.
    """
    audio_bytes, content_type = download_whatsapp_media(
        empresa=empresa,
        media_id=media_id,
    )

    tmp_wav: Optional[str] = None
    try:
        logger.info(
            "[TRANSCRIPTION] Audio descargado de WhatsApp (%s bytes, content_type=%s)",
            len(audio_bytes),
            content_type,
        )
        tmp_wav = _convert_whatsapp_bytes_to_wav(audio_bytes, content_type)
        logger.info("[TRANSCRIPTION] WAV temporal generado: %s", tmp_wav)

        text = _transcribe_wav_with_sdk(tmp_wav, language=language)
        logger.info("[TRANSCRIPTION] Texto reconocido por Azure Speech: %s", text)
        return text.strip()
    finally:
        if tmp_wav and os.path.exists(tmp_wav):
            try:
                os.remove(tmp_wav)
            except OSError:
                logger.warning("[TRANSCRIPTION] No se pudo borrar el WAV temporal: %s", tmp_wav)
