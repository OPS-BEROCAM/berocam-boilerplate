# =============================================================
# Servicio de MEDIA (capa de orquestación de negocio)
# -------------------------------------------------------------
# Responsabilidades:
#   - Generar rutas (blob_name) ESTABLES por tenant (solo empresa_id).
#   - Mantener nombres legibles (slug del nombre original).
#   - Evitar colisiones (timestamp + UUID corto) para ficheros generales.
#   - Subir/leer/borrar delegando en la capa de infra (storage.py).
#
# No hace:
#   - Control de permisos/tenancy → eso se valida en los endpoints.
#   - Conocer proveedor de almacenamiento → lo decide infra según settings.
#
# Rutas generadas (ejemplos):
#   Logo fijo:
#     tenants/<empresa_id>/logos/logo.svg
#
#   Fichero general:
#     tenants/<empresa_id>/files/2025/08/reporte_anual_20250810T183012_8c1a3d45.pdf
# =============================================================

from __future__ import annotations

import os
import re
import unicodedata
import uuid
from datetime import datetime
from typing import Tuple

from fastapi import UploadFile

from app.infra.storage import (
    upload_stream as _upload_stream,
    download_bytes as _download_bytes,
    delete_blob as _delete_blob,
)

# -------------------------------------------------------------
# Helpers de normalización y rutas
# -------------------------------------------------------------

def _slugify_filename(filename: str | None) -> tuple[str, str]:
    """
    Normaliza un nombre de archivo a una forma segura/legible:

      - Separa nombre y extensión.
      - Elimina acentos y caracteres no ASCII.
      - Pasa a minúsculas.
      - Sustituye secuencias no [a-z0-9] por '_' (guion bajo).
      - Elimina '_' al principio y al final.

    Devuelve (name_slug, ext) donde ext incluye el punto ('.png', '.pdf', ...).
    Usa ('file', '.bin') si no hay nombre o extensión.
    """
    if not filename or "." not in filename:
        return ("file", ".bin")

    base, ext = os.path.splitext(filename)

    # Normaliza/elimina acentos
    base = unicodedata.normalize("NFKD", base).encode("ascii", "ignore").decode("ascii")

    # Minúsculas
    base = base.lower()

    # Reemplaza cualquier secuencia no alfanumérica por '_'
    base = re.sub(r"[^a-z0-9]+", "_", base).strip("_")

    # Extensión en minúsculas; fallback '.bin'
    ext = (ext or ".bin").lower()

    if not base:
        base = "file"

    return base, ext


def _tenant_prefix(empresa_id: str) -> str:
    """
    Prefijo estable del tenant (SOLO empresa_id para evitar migraciones si cambia el dominio).
    Ej.: tenants/<empresa_id>
    """
    if not empresa_id:
        raise ValueError("empresa_id es obligatorio")
    return f"tenants/{empresa_id}"


def make_logo_blob_name(empresa_id: str, original_filename: str | None) -> str:
    """
    Genera la ruta del LOGO con nombre fijo conservando la extensión original:

      tenants/<empresa_id>/logos/logo.<ext>

    Si el archivo no trae extensión, usa '.png' por defecto.
    """
    _, ext = _slugify_filename(original_filename or "logo.png")
    if not ext:
        ext = ".png"
    when = datetime.utcnow().strftime("%Y%m%dT%H%M%S")
    rnd = uuid.uuid4().hex[:8]
    return f"{_tenant_prefix(empresa_id)}/logos/logo_{when}_{rnd}{ext}"


def make_file_blob_name(empresa_id: str, original_filename: str | None) -> str:
    """
    Genera la ruta para un FICHERO GENERAL (no logo) con nombre legible y único:

      tenants/<empresa_id>/files/YYYY/MM/<name_slug>_<YYYYMMDDThhmmss>_<uuid8><ext>

    Donde:
      - name_slug = nombre original “slugificado”
      - ext       = extensión original en minúsculas (p.ej. ".pdf")
      - uuid8     = primeros 8 chars de un UUID v4
    """
    name_slug, ext = _slugify_filename(original_filename or "file.bin")
    when = datetime.utcnow().strftime("%Y%m%dT%H%M%S")
    rnd = uuid.uuid4().hex[:8]
    return f"{_tenant_prefix(empresa_id)}/files/{when[:4]}/{when[4:6]}/{name_slug}_{when}_{rnd}{ext}"


# -------------------------------------------------------------
# API del servicio (lo que usan los endpoints/otros servicios)
# -------------------------------------------------------------

def upload_file(
    file: UploadFile,
    *,
    empresa_id: str,
    is_logo: bool = False,
    blob_name: str | None = None,
    is_public: bool= False,
    content_type : str| None = None
    
) -> str:
    """
    Sube el archivo en STREAMING y devuelve el 'blob_name' (ruta lógica en el storage).

    Parámetros:
      - file: UploadFile recibido por FastAPI (es un stream listo).
      - empresa_id: ID del tenant (obligatorio para namespacing).
      - is_logo: True → sube a 'logos/logo.<ext>' (sobrescribe).
                  False → sube a 'files/YYYY/MM/<slug>_<fecha>_<uuid8>.<ext>'.
      - blob_name: ruta exacta opcional (si se pasa, se usa tal cual).

    Devuelve:
      - str: blob_name guardado (guárdalo en tu DB; p. ej., Empresa.logo_url).

    Notas:
      - Este servicio NO valida permisos; hazlo en la capa de endpoints.
      - El backend real (local/Azure) lo decide la capa de infra según settings.
    """
    if not empresa_id:
        raise ValueError("empresa_id es obligatorio")

    if blob_name:
        final = blob_name
    elif is_logo:
        final = make_logo_blob_name(empresa_id, file.filename)
    else:
        final = make_file_blob_name(empresa_id, file.filename)
    
    # Subida en streaming (sin persistir el archivo en disco del servidor)
    return _upload_stream(
        final,
        file.file,
        file.content_type or content_type or "application/octet-stream",
        is_public
    )


def get_file(blob_name: str) -> Tuple[bytes, str]:
    """
    Descarga un archivo por su 'blob_name' y devuelve (contenido_bytes, content_type).

    - No valida permisos/tenancy (valídalo en el endpoint antes de invocar).
    - El content_type se obtiene del proveedor (o por extensión si estás en local).
    """
    if not blob_name:
        raise ValueError("blob_name es obligatorio")
    return _download_bytes(blob_name)


def delete_file(blob_name: str) -> None:
    """
    Borra un archivo por su 'blob_name'. Idempotente:
    - Si el blob no existe, no lanza error.
    - No hace control de permisos; valida en el endpoint (tenant) antes.

    Uso típico (en el endpoint):
      1) Validar que blob_name empieza por f"tenants/{empresa.id}/"
      2) Llamar a delete_file(blob_name)
    """
    if not blob_name:
        raise ValueError("blob_name es obligatorio")
    _delete_blob(blob_name)
