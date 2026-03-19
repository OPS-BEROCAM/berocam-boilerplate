# app/services/qr_utils.py
from __future__ import annotations
import base64
import json
import logging
import qrcode
import re
from io import BytesIO
from urllib.parse import quote
from uuid import UUID

from starlette.datastructures import UploadFile as StarletteUploadFile

from app.core.config import settings
from app.models.empresa import Empresa
from app.models.orden_servicio import OrdenServicio
from app.models.acceso import Acceso
from app.services.media import upload_file

logger = logging.getLogger(__name__)

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
CTRL_RE = re.compile(r"[\x00-\x1F\x7F]")

def build_access_qr_value(empresa: Empresa, orden: OrdenServicio) -> str:
    """
    Texto EXACTO que debe contener el código QR físico.
    Ejemplo: "olistica/OLI-000123"
    """
    if not empresa.dominio or not orden.codigo:
        raise ValueError("Empresa sin dominio o orden sin código.")
    return f"{empresa.dominio}/{orden.codigo}"

def build_acceso_qr_value(empresa: Empresa, acceso: Acceso) -> str:
    """
    Payload del QR para accesos. Se incluye toda la info relevante.
    """
    payload = {
        "empresa_id": str(empresa.id),
        "acceso_id": str(acceso.id),
        "edificio_id": str(acceso.edificio_id),
        "nombre_completo": acceso.nombre_completo,
        "email": acceso.email,
        "telefono": acceso.telefono,
        "numero_documento": acceso.numero_documento,
        "matricula_vehiculo": acceso.matricula_vehiculo,
        "num_acompanantes": acceso.num_acompanantes,
        "fecha_hora_entrada": acceso.fecha_hora_entrada.isoformat(),
        "fecha_hora_salida": acceso.fecha_hora_salida.isoformat(),
        "margen_entrada": acceso.margen_entrada,
        "margen_salida": acceso.margen_salida,
    }
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))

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

def _make_qr_png(value: str) -> bytes:
    qr = qrcode.QRCode(
        version=1,
        box_size=8,
        border=2,
    )
    qr.add_data(value)
    qr.make(fit=True)

    img = qr.make_image(fill_color="black", back_color="white")
    img = img.convert("RGB")

    buf = BytesIO()
    img.save(buf, format="PNG", optimize=True,bits=8)
    return buf.getvalue()


def build_qr_png_bytes(value: str) -> bytes:
    """
    Devuelve los bytes PNG del QR para `value`.
    """
    return _make_qr_png(value)


def _clean_blob_name(s: str) -> str:
    return CTRL_RE.sub("", ANSI_RE.sub("", s or "")).strip()


def build_public_qr_png_link(*, empresa: Empresa, file_stem: str, png_bytes: bytes) -> str | None:
    """
    Sube el PNG del QR a media pública y devuelve la URL final para WhatsApp.
    """
    try:
        uploadable = StarletteUploadFile(
            filename=f"{file_stem}.png",
            file=BytesIO(png_bytes),
        )
        blob_name = upload_file(
            file=uploadable,
            empresa_id=str(empresa.id),
            is_logo=False,
            blob_name=f"{file_stem}.png",
            is_public=True,
            content_type="image/png",
        )
        safe_blob = _clean_blob_name(blob_name)
        if safe_blob != blob_name:
            logger.warning("[QR] blob_name saneado: in=%r out=%r", blob_name, safe_blob)

        return (
            f"{settings.AZURE_STORAGE_CONECTION}"
            f"{settings.AZURE_STORAGE_PUBLIC_CONTAINER}/{safe_blob}"
        )
    except Exception:
        logger.exception("[QR] Error generando link público del QR")
        return None


def build_qr_data_uri(value: str) -> str:
    """
    (opcional) data URI, por si lo quieres para otra cosa.
    """
    png_bytes = _make_qr_png(value)
    b64 = base64.b64encode(png_bytes).decode("ascii")
    return f"data:image/png;base64,{b64}"
