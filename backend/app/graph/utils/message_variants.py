from __future__ import annotations

from typing import Optional

from app.services.llm import llm_dec
from app.utils.logger import logger


def generate_message_variant(template: str, lang_tag: Optional[str]) -> str:
    base = (template or "").strip()
    if not base:
        return ""

    target_lang = (lang_tag or "es").strip() or "es"
    prompt = (
        "Reescribe el mensaje manteniendo el mismo significado y el mismo propósito.\n"
        "Reglas:\n"
        "- Devuelve SOLO el mensaje final, sin comillas, sin markdown.\n"
        "- No añadas información nueva.\n"
        "- Mantén un tono breve y natural.\n"
        f"Idioma objetivo: {target_lang}\n"
        f"Mensaje base: \"{base}\""
    )

    try:
        resp = llm_dec.invoke(prompt)
        content = (getattr(resp, "content", "") or "").strip()
        if content:
            return content
    except Exception:
        logger.exception("[message_variants] error generando variante de mensaje")

    return base
