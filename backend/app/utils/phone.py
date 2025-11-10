# app/utils/phone.py
from __future__ import annotations

from typing import Optional

import phonenumbers
from phonenumbers import PhoneNumberFormat, NumberParseException

# Región por defecto (puedes cambiarla a "ES" si quieres)
DEFAULT_REGION = "DO"  # República Dominicana


class PhoneNumberError(ValueError):
    """Error de validación/normalización de teléfono."""


def parse_phone(
    raw: Optional[str],
    default_region: str = DEFAULT_REGION,
) -> Optional[phonenumbers.PhoneNumber]:
    """
    Parsea y valida un número de teléfono usando phonenumbers.

    - raw: lo que introduce el usuario (puede llevar espacios, guiones, etc.)
    - default_region: región por defecto si no viene prefijo internacional (ej: "DO", "ES").

    Devuelve un objeto PhoneNumber o None si raw está vacío.
    Lanza PhoneNumberError si el número no es válido.
    """
    if raw is None:
        return None

    raw = raw.strip()
    if not raw:
        return None

    try:
        parsed = phonenumbers.parse(raw, default_region)
    except NumberParseException as exc:
        raise PhoneNumberError(f"Número de teléfono inválido: {raw}") from exc

    if not phonenumbers.is_valid_number(parsed):
        raise PhoneNumberError(f"Número de teléfono no válido o incompleto: {raw}")

    return parsed


def normalize_phone_for_storage(
    raw: Optional[str],
    default_region: str = DEFAULT_REGION,
) -> Optional[str]:
    """
    Normaliza un número para ALMACENARLO en base de datos en formato 'WhatsApp':

      - Solo dígitos, SIN el '+' inicial.
      - Siempre con código de país delante (E.164 sin '+').

    Ejemplos:
      "809 555 1234"      -> "18095551234"
      "+1 829-333-2211"   -> "18293332211"
      "0034 678 901 234"  -> "34678901234"

    Devuelve None si raw viene vacío.
    Lanza PhoneNumberError si el número no es válido.
    """
    parsed = parse_phone(raw, default_region=default_region)
    if parsed is None:
        return None

    # E.164 → "+18095551234"
    e164 = phonenumbers.format_number(parsed, PhoneNumberFormat.E164)
    # Guardamos sin el '+'
    return e164.lstrip("+")


def format_phone_international(stored: Optional[str]) -> Optional[str]:
    """
    Formatea un número almacenado (solo dígitos, con código de país, sin '+')
    a formato internacional legible.

    Ejemplos:
      "18095551234"  -> "+1 809-555-1234" (según reglas del país)
      "34678901234"  -> "+34 678 90 12 34"
    """
    if stored is None:
        return None

    stored = stored.strip()
    if not stored:
        return None

    # Asegurarnos de que son solo dígitos
    digits = "".join(ch for ch in stored if ch.isdigit())
    if not digits:
        return None

    try:
        parsed = phonenumbers.parse("+" + digits)  # ya lleva código de país
        return phonenumbers.format_number(parsed, PhoneNumberFormat.INTERNATIONAL)
    except NumberParseException:
        # Fallback simple: añadimos '+' y devolvemos tal cual
        return f"+{digits}"


def format_phone_national(
    stored: Optional[str],
    fallback_region: str = DEFAULT_REGION,
) -> Optional[str]:
    """
    Formatea un número almacenado a formato NACIONAL del país detectado.
    Si no puede detectar país, usa fallback_region.

    Ejemplos (según país):
      "18095551234"  -> "809-555-1234"  (RD/US)
      "34678901234"  -> "678 90 12 34"  (ES)
    """
    if stored is None:
        return None

    stored = stored.strip()
    if not stored:
        return None

    digits = "".join(ch for ch in stored if ch.isdigit())
    if not digits:
        return None

    try:
        parsed = phonenumbers.parse("+" + digits)
    except NumberParseException:
        try:
            parsed = phonenumbers.parse(digits, fallback_region)
        except NumberParseException:
            return digits  # último recurso: devolvemos los dígitos tal cual

    try:
        return phonenumbers.format_number(parsed, PhoneNumberFormat.NATIONAL)
    except Exception:
        return digits
