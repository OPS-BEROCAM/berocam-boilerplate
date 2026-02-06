# app/graph/tools_schemas/accesos.py
from __future__ import annotations
from pydantic import BaseModel, Field, ConfigDict
from typing import Optional, Any, Dict

class CrearAccesoArgs(BaseModel):
    edificio_id: Optional[str] = Field(
        default=None,
        description=(
            "UUID del edificio, solo si el flujo de negocio exige elegir uno explícitamente. "
            "En el caso normal, NO lo envíes: el sistema usará automáticamente el edificio "
            "principal de la empresa."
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
        description="UUID de la dirección de la cuenta (si aplica)."
    )
    nombre_completo: str = Field(
        description="Nombre completo de la persona autorizada."
    )
    email: Optional[str] = Field(
        default=None,
        description="Email del autorizado (para enviarle el QR)."
    )
    telefono: Optional[str] = Field(
        default=None,
        description="Teléfono del autorizado (para enviarle el QR por WhatsApp)."
    )
    numero_documento: Optional[str] = Field(
        default=None, description="Documento de identidad del autorizado."
    )
    enviar_autorizado: bool = Field(
        default=True,
        description="Si es true, se le envía el acceso al autorizado por email/WhatsApp."
    )
    matricula_vehiculo: Optional[str] = Field(
        default=None, description="Matrícula del vehículo, si aplica."
    )
    num_acompanantes: Optional[int] = Field(
        default=0, description="Número de acompañantes."
    )
    fecha_hora_entrada: str = Field(
        description="Fecha/hora de entrada en formato ISO, p.ej. '2025-11-11T18:30'."
    )
    fecha_hora_salida: str = Field(
        description="Fecha/hora de salida en formato ISO, p.ej. '2025-11-11T20:30'."
    )
    margen_entrada: Optional[int] = Field(
        default=0, description="Margen de entrada en minutos."
    )
    margen_salida: Optional[int] = Field(
        default=0, description="Margen de salida en minutos."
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
            "UUID del acceso a cancelar. Si no se aporta, se usará el acceso seleccionado "
            "en el contexto si existe."
        ),
    )
    echo: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Eco opcional para debug o trazas.",
    )
