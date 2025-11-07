# app/services/qr_utils.py
from __future__ import annotations
from uuid import UUID
from urllib.parse import quote

from app.core.config import settings
from app.models.empresa import Empresa
from app.models.orden_servicio import OrdenServicio

def build_access_qr_value(empresa: Empresa, orden: OrdenServicio) -> str:
    """
    Texto EXACTO que debe contener el código QR físico.
    Ejemplo: "olistica/OLI-000123"
    """
    if not empresa.dominio or not orden.codigo:
        raise ValueError("Empresa sin dominio o orden sin código.")
    return f"{empresa.dominio}/{orden.codigo}"

def build_reader_url(empresa: Empresa, asignacion_id: UUID, qr_value: str) -> str:
    """
    URL que se envía al CLIENTE para que abra el lector.
    En el front tendrás una ruta tipo /{dominio}/acceso/:asignacionId
    que leerá el parámetro expected.
    """
    base = getattr(settings, "FRONTEND_URL", "http://localhost:5173")
    return f"{base}/{empresa.dominio}/acceso/{asignacion_id}?expected={quote(qr_value)}"

def build_operator_qr_url(empresa: Empresa, qr_value: str) -> str:
    """
    URL que se envía al OPERADOR para que muestre el QR en pantalla.
    """
    base = getattr(settings, "FRONTEND_URL", "http://localhost:5173")
    return f"{base}/{empresa.dominio}/qr-operador?value={quote(qr_value)}"