# app/infra/storage.py
# ------------------------------------------------------------
# Capa de INFRAESTRUCTURA para almacenamiento de ficheros.
# Expone una interfaz mínima:
#   - upload_stream(blob_name, stream, content_type) -> str
#   - download_bytes(blob_name) -> (bytes, content_type)
#
# En LOCAL (ENVIRONMENT="local"):
#   Guarda/lee en disco (LOCAL_MEDIA_DIR).
# En STAGING/PRODUCTION:
#   Usa Azure Blob Storage (AZURE_STORAGE_ACCOUNT, AZURE_STORAGE_KEY,
#   AZURE_STORAGE_CONTAINER).
#
# Esta capa NO conoce tu dominio de negocio (empresa, roles, etc.).
# ------------------------------------------------------------

from __future__ import annotations
import logging

import mimetypes
import pathlib
from typing import Tuple

from azure.storage.blob import BlobServiceClient, ContentSettings
from app.core.config import settings  # tu Settings que lee del .env

# ---------- Utilidades internas ----------

def _guess_content_type(name: str, default: str = "application/octet-stream") -> str:
    """
    Intenta inferir el MIME type por la extensión del archivo.
    Fallback a 'application/octet-stream' si no se puede inferir.
    """
    ct, _ = mimetypes.guess_type(name)
    return ct or default

def _is_local() -> bool:

    return False
    """
    Determina si estamos en entorno LOCAL (para decidir backend de almacenamiento).
    """
    #return settings.ENVIRONMENT == "local"


# ---------- Backend LOCAL (filesystem) ----------

def _local_base() -> pathlib.Path:
    """
    Devuelve la carpeta base local donde se guardan los archivos.
    Crea la carpeta si no existe.
    """
    base = pathlib.Path(settings.LOCAL_MEDIA_DIR).resolve()
    base.mkdir(parents=True, exist_ok=True)
    return base

def _local_upload(blob_name: str, stream, content_type: str) -> str:
    """
    Sube un archivo al sistema de ficheros local escribiendo el stream.
    - blob_name: ruta lógica (subcarpetas incluidas) relativa al directorio base
    - stream: objeto file-like (p.ej. UploadFile.file en FastAPI)
    - content_type: no se utiliza en local, se mantiene por compatibilidad
    """
    path = _local_base() / blob_name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(stream.read())  # streaming: leemos y escribimos directo
    return blob_name

def _local_download(blob_name: str) -> Tuple[bytes, str]:
    """
    Descarga un archivo del filesystem local.
    Devuelve el binario y el content-type inferido por extensión.
    """
    path = _local_base() / blob_name
    if not path.exists():
        raise FileNotFoundError(blob_name)
    return path.read_bytes(), _guess_content_type(path.name)

# ---------- Backend AZURE (Blob Storage) ----------

def _azure_client() -> BlobServiceClient:
    """
    Construye la instancia de Azure Blob con credenciales por clave de cuenta.
    Si prefieres Managed Identity, aquí es donde lo cambiarías.
    """
    logging.getLogger("azure.storage").setLevel(logging.WARNING)

    if not settings.AZURE_STORAGE_ACCOUNT or not settings.AZURE_STORAGE_KEY:
        raise RuntimeError("Faltan AZURE_STORAGE_ACCOUNT o AZURE_STORAGE_KEY en .env")
    return BlobServiceClient(
        f"https://{settings.AZURE_STORAGE_ACCOUNT}.blob.core.windows.net",
        credential=settings.AZURE_STORAGE_KEY,
    )

def _azure_upload(blob_name: str, stream, content_type: str,is_public = False) -> str:
    """
    Sube el stream directamente a Azure Blob Storage.
    Usa overwrite=True para reemplazar si ya existe.
    ContentSettings asegura servir el MIME correcto después.
    """
    client = _azure_client()
    if is_public:
        container = settings.AZURE_STORAGE_PUBLIC_CONTAINER
    else:
        container = settings.AZURE_STORAGE_CONTAINER
    bc = client.get_blob_client(container=container, blob=blob_name)
    logging.getLogger("azure.storage").setLevel(logging.WARNING)

    bc.upload_blob(
        stream,
        overwrite=True,
        content_settings=ContentSettings(
            content_type=content_type or _guess_content_type(blob_name)
        ),
    )
    return blob_name

def _azure_download(blob_name: str) -> Tuple[bytes, str]:
    """
    Descarga un blob desde Azure y devuelve (bytes, content_type).
    Lanza FileNotFoundError si no existe el blob.
    """
    client = _azure_client()
    container = settings.AZURE_STORAGE_CONTAINER
    bc = client.get_blob_client(container=container, blob=blob_name)
    if not bc.exists():
        raise FileNotFoundError(blob_name)
    dl = bc.download_blob()
    data = dl.readall()
    ct = getattr(dl.properties, "content_settings", None)
    media_type = getattr(ct, "content_type", None) or _guess_content_type(blob_name)
    return data, media_type

# ---------- API pública del módulo ----------

def upload_stream(blob_name: str, stream, content_type: str,is_public = False )-> str:
    """
    Sube un archivo en streaming y devuelve el blob_name (clave lógica).
    Elige backend automáticamente según ENVIRONMENT.
    """
    if _is_local():
        return _local_upload(blob_name, stream, content_type)
    return _azure_upload(blob_name, stream, content_type, is_public)

def download_bytes(blob_name: str) -> Tuple[bytes, str]:
    """
    Descarga un archivo y devuelve (contenido, content_type).
    Elige backend automáticamente según ENVIRONMENT.
    """
    if _is_local():
        return _local_download(blob_name)
    return _azure_download(blob_name)
 
# app/infra/storage.py (añade al final)
from typing import Optional

def _local_delete(blob_name: str) -> None:
    """
    Borra un archivo del filesystem local. Si no existe, no lanza error.
    """
    path = _local_base() / blob_name
    try:
        path.unlink(missing_ok=True)  # Python 3.8+: usa try/except si estás en 3.7
    except FileNotFoundError:
        pass

def _azure_delete(blob_name: str) -> None:
    """
    Borra un blob en Azure. La operación es idempotente:
    si el blob no existe, no lanza error.
    """
    client = _azure_client()
    container = settings.AZURE_STORAGE_CONTAINER
    bc = client.get_blob_client(container=container, blob=blob_name)
    try:
        bc.delete_blob(delete_snapshots="include")
    except Exception:
        # Azure SDK no lanza por default si no existe, pero por si acaso
        pass

def delete_blob(blob_name: str) -> None:
    """
    Borra un blob (archivo) dado su nombre lógico.

    - En LOCAL -> borra del filesystem.
    - En PROD  -> borra del contenedor de Azure.
    - Idempotente: no falla si el archivo no existe.
    """
    if _is_local():
        return _local_delete(blob_name)
    return _azure_delete(blob_name)

