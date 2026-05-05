# app/graph/tools_schemas/accesos.py
from __future__ import annotations
from pydantic import BaseModel, Field, ConfigDict
from typing import Optional, Any, Dict


def _ask_spec_i18n(
    *,
    es_label: str,
    en_label: str,
    fr_label: str,
    es_ask: str,
    en_ask: str,
    fr_ask: str,
) -> Dict[str, Dict[str, str]]:
    return {
        "label_i18n": {
            "es": es_label,
            "en": en_label,
            "fr": fr_label,
        },
        "ask_i18n": {
            "es": es_ask,
            "en": en_ask,
            "fr": fr_ask,
        },
    }


class CrearAccesoArgs(BaseModel):
    edificio_id: Optional[str] = Field(
        default=None,
        description=(
            "UUID del edificio, solo si el flujo de negocio exige elegir uno explícitamente. "
            "En el caso normal, NO lo envíes: el sistema usará automáticamente el edificio "
            "principal de la empresa. Si hay que elegir, toma el id de la lista devuelta por "
            "`edificios.listar_edificios` (no está en llm_ctx.views)."
        ),
    )
    edificio_nombre: Optional[str] = Field(
        default=None,
        description=(
            "Nombre del edificio, como ayuda opcional cuando existan varios edificios por empresa. "
            "En el caso actual normalmente no es necesario; el sistema elegirá el edificio "
            "principal de la empresa."
        ),
    )
    direccion_id: Optional[str] = Field(
        default=None,
        description=(
            "UUID de la dirección de la cuenta (si aplica). "
            "Usa el id de `llm_ctx.views.address.address_list` "
            "(o `llm_ctx.views.selected.selected_address_id` si ya hay una dirección seleccionada)."
            " VIEW=address.address_list"
        ),
        json_schema_extra=_ask_spec_i18n(
            es_label="Dirección asociada",
            en_label="Associated address",
            fr_label="Adresse associée",
            es_ask="¿Qué dirección deseas asociar al acceso?",
            en_ask="Which address would you like to associate with the access?",
            fr_ask="Quelle adresse souhaitez-vous associer à l'accès ?",
        ),
    )
    nombre_completo: str = Field(
        description="Nombre completo de la persona autorizada.",
        json_schema_extra=_ask_spec_i18n(
            es_label="Nombre completo",
            en_label="Full name",
            fr_label="Nom complet",
            es_ask="¿Cuál es el nombre completo de la persona autorizada?",
            en_ask="What is the full name of the authorized person?",
            fr_ask="Quel est le nom complet de la personne autorisée ?",
        ),
    )
    email: Optional[str] = Field(
        default=None,
        description="Email del autorizado (para enviarle el QR).",
        json_schema_extra=_ask_spec_i18n(
            es_label="Correo electrónico",
            en_label="Email address",
            fr_label="Adresse e-mail",
            es_ask="¿Cuál es el correo electrónico de la persona autorizada?",
            en_ask="What is the email address of the authorized person?",
            fr_ask="Quelle est l'adresse e-mail de la personne autorisée ?",
        ),
    )
    telefono: Optional[str] = Field(
        default=None,
        description="Teléfono del autorizado (para enviarle el QR por WhatsApp).",
        json_schema_extra=_ask_spec_i18n(
            es_label="Teléfono móvil",
            en_label="Mobile phone number",
            fr_label="Numéro de téléphone mobile",
            es_ask="¿Cuál es el teléfono móvil de la persona autorizada?",
            en_ask="What is the mobile phone number of the authorized person?",
            fr_ask="Quel est le numéro de téléphone mobile de la personne autorisée ?",
        ),
    )
    numero_documento: Optional[str] = Field(
        default=None,
        description="Documento de identidad del autorizado.",
        json_schema_extra=_ask_spec_i18n(
            es_label="Número de documento",
            en_label="Identification number",
            fr_label="Numéro de document d'identité",
            es_ask="¿Cuál es el número de documento de identidad de la persona autorizada?",
            en_ask="What is the identification number of the authorized person?",
            fr_ask="Quel est le numéro de document d'identité de la personne autorisée ?",
        ),
    )
    enviar_autorizado: bool = Field(
        default=True,
        description="Si es true, se le envía el acceso al autorizado por email/WhatsApp.",
        json_schema_extra=_ask_spec_i18n(
            es_label="Enviar al autorizado",
            en_label="Send the access to the authorized person",
            fr_label="Envoyer l'accès à la personne autorisée",
            es_ask="¿Deseas que enviemos el acceso al autorizado por email/WhatsApp? (Sí/No)",
            en_ask="Would you like us to send the access to the authorized person by email/WhatsApp? (Yes/No)",
            fr_ask="Souhaitez-vous que nous envoyions l'accès à la personne autorisée par e-mail/WhatsApp ? (Oui/Non)",
        ),
    )
    matricula_vehiculo: Optional[str] = Field(
        default=None,
        description="Matrícula del vehículo, si aplica.",
        json_schema_extra=_ask_spec_i18n(
            es_label="Matrícula del vehículo",
            en_label="Vehicle license plate number",
            fr_label="Plaque d'immatriculation du véhicule",
            es_ask="¿Cuál es la matrícula del vehículo?",
            en_ask="What is the vehicle license plate number?",
            fr_ask="Quelle est la plaque d'immatriculation du véhicule ?",
        ),
    )
    num_acompanantes: Optional[int] = Field(
        default=0,
        description="Número de acompañantes.",
        json_schema_extra=_ask_spec_i18n(
            es_label="Número de acompañantes",
            en_label="Number of accompanying persons",
            fr_label="Nombre d'accompagnants",
            es_ask="¿Cuántos acompañantes habrá?",
            en_ask="How many accompanying persons will there be?",
            fr_ask="Combien d'accompagnants y aura-t-il ?",
        ),
    )
    fecha_hora_entrada: str = Field(
        description="Fecha/hora de entrada en formato ISO, p.ej. '2025-11-11T18:30'.",
        json_schema_extra=_ask_spec_i18n(
            es_label="Fecha y hora de entrada",
            en_label="Entry date and time",
            fr_label="Date et heure d'entrée",
            es_ask="¿Cuál es la fecha y hora de entrada?",
            en_ask="What is the entry date and time?",
            fr_ask="Quelle est la date et l'heure d'entrée ?",
        ),
    )
    fecha_hora_salida: str = Field(
        description="Fecha/hora de salida en formato ISO, p.ej. '2025-11-11T20:30'.",
        json_schema_extra=_ask_spec_i18n(
            es_label="Fecha y hora de salida",
            en_label="Exit date and time",
            fr_label="Date et heure de sortie",
            es_ask="¿Cuál es la fecha y hora de salida?",
            en_ask="What is the exit date and time?",
            fr_ask="Quelle est la date et l'heure de sortie ?",
        ),
    )
    margen_entrada: Optional[int] = Field(
        default=0,
        description="Margen de entrada en minutos.",
        json_schema_extra=_ask_spec_i18n(
            es_label="Margen de entrada",
            en_label="Entry margin in minutes",
            fr_label="Marge d'entrée en minutes",
            es_ask="¿Cuál es el margen de entrada en minutos?",
            en_ask="What is the entry margin in minutes?",
            fr_ask="Quelle est la marge d'entrée en minutes ?",
        ),
    )
    margen_salida: Optional[int] = Field(
        default=0,
        description="Margen de salida en minutos.",
        json_schema_extra=_ask_spec_i18n(
            es_label="Margen de salida",
            en_label="Exit margin in minutes",
            fr_label="Marge de sortie en minutes",
            es_ask="¿Cuál es el margen de salida en minutos?",
            en_ask="What is the exit margin in minutes?",
            fr_ask="Quelle est la marge de sortie en minutes ?",
        ),
    )

class CrearAccesoResult(BaseModel):
    id: str
    nombre_completo: str
    estado: str
    fecha_hora_entrada: str
    fecha_hora_salida: str
    qr_value: str
    qr_url_operador: str
    resumen: str


class EliminarAccesoArgs(BaseModel):
    """
    Cancela un acceso existente (no elimina el registro, solo cambia el estado a 'cancelado').
    """

    model_config = ConfigDict(extra="ignore")

    acceso_id: Optional[str] = Field(
        default=None,
        description=(
            "UUID del acceso a cancelar. Usa el id de `llm_ctx.views.accesses.access_list` "
            "(o `llm_ctx.views.selected.selected_access_id` si ya hay uno seleccionado). "
            "Si no se aporta, se usará el acceso seleccionado en el contexto si existe. "
            "VIEW=accesses.access_list"
        ),
    )
    echo: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Eco opcional para debug o trazas.",
    )
