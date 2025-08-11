# ============================================================
# Rutas de media MULTITENANT (sin declarar {dominio} aquí porque
# lo aplica tu main.py y la dependencia get_empresa_actual).
#
# Endpoints:
#   POST   /media/upload               → subir en streaming
#   GET    /media/file/{blob_path}     → lectura pública (p.ej., logos en login)
#   GET    /media/secure/{blob_path}   → lectura autenticada (privado)
#   DELETE /media/{blob_path}          → borrar blob del tenant actual
#
# Validación de tenant:
#   Todas las lecturas/borrados validan que blob_path empieza por
#   'tenants/{empresa.id}/' para evitar “saltos de tenant”.
# ============================================================

from __future__ import annotations

from urllib.parse import unquote

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Path,
    Response,
    UploadFile,
    status,
)
from pydantic import BaseModel

from app.core.config import settings
from app.models.empresa import Empresa
from app.models import User
from app.services.media import upload_file, get_file, delete_file
from app.api.deps import get_empresa_actual, get_current_user  # ya los tienes

router = APIRouter(tags=["media"])

# ---------- Modelos ----------
class UploadResponse(BaseModel):
    blob_name: str


# ---------- SUBIR ----------
@router.post(
    "/media/upload",
    response_model=UploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Sube un archivo en streaming y devuelve su blob_name",
)
async def media_upload(
    empresa: Empresa = Depends(get_empresa_actual),
    file: UploadFile = File(...),
    is_logo: bool = Form(False),
    blob_name: str | None = Form(None),
):
    """
    Sube un archivo al storage con namespacing por tenant:

    - **is_logo=true** → `tenants/<empresa_id>/logos/logo.<ext>` (sobrescribe)
    - **is_logo=false** (default) → `tenants/<empresa_id>/files/YYYY/MM/<slug>_<fecha>_<uuid8>.<ext>`
    - **blob_name** informado → se usa tal cual (omite convención)
    """
    try:
        print("Subiendo puto archivo", file.filename, "is_logo:", is_logo, "blob_name:", blob_name)
        saved = upload_file(
            file=file,
            empresa_id=str(empresa.id),
            is_logo=is_logo,
            blob_name=blob_name,
        )
        print("Archivo subido con blob_name:", saved)
        return UploadResponse(blob_name=saved)
    except ValueError as ve:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Upload error: {e}")

@router.post("/media/upload-echo")
async def media_upload_echo(file: UploadFile = File(...), is_logo: str | bool | None = Form(None)):
    data = await file.read()
    print("Archivo recibido:", file.filename, "is_logo:", is_logo, "bytes:", len(data))
    return {
        "filename": file.filename,
        "content_type": file.content_type,
        "bytes": len(data)
    }
# ---------- LECTURA PÚBLICA (p.ej., logos en login) ----------
@router.get(
    "/media/file/{blob_path:path}",
    summary="Devuelve el binario (proxy) listo para usar en img/src o descargas",
)
async def media_get(
 
    empresa: Empresa = Depends(get_empresa_actual),
    blob_path: str = Path(..., description="Ruta lógica guardada en BD (URL-encoded)"),
):
    """
    Lectura pública (sin auth). Aún así, **validamos tenant** por prefijo.
    En el front, usa `encodeURIComponent(blob_name)`.
    """
    decoded = unquote(blob_path)
    expected_prefix = f"tenants/{empresa.id}/"
    if not decoded.startswith(expected_prefix):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Blob ajeno al tenant")

    try:
        print("Leyendo archivo:", decoded)
        data, ct = get_file(decoded)
    except FileNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No encontrado")

    #cache = "no-store" if settings.ENVIRONMENT == "local" else "public, max-age=31536000, inmutable"
    cache = "public, max-age=31536000, inmutable"
    return Response(content=data, media_type=ct, headers={"Cache-Control": cache})


# ---------- LECTURA SEGURA (requiere token) ----------
@router.get(
    "/media/secure/{blob_path:path}",
    summary="Devuelve el binario (proxy) SOLO si hay login y el blob pertenece al tenant",
)
async def media_get_secure(
    empresa: Empresa = Depends(get_empresa_actual),
    current_user: User = Depends(get_current_user),  # tu dependencia de auth obligatoria
    blob_path: str = Path(..., description="Ruta lógica guardada en BD (URL-encoded)"),
):
    """
    Igual que /media/file pero REQUIERE autenticación.
    Útil para documentos privados del tenant.
    """
    decoded = unquote(blob_path)
    expected_prefix = f"tenants/{empresa.id}/"
    if not decoded.startswith(expected_prefix):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Blob ajeno al tenant")

    try:
        data, ct = get_file(decoded)
    except FileNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No encontrado")

    # En seguro puedes marcar caché privada o deshabilitarla
    return Response(content=data, media_type=ct, headers={"Cache-Control": "private, max-age=600"})


# ---------- BORRADO (requiere token) ----------
@router.delete(
    "/media/{blob_path:path}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Borra un blob del tenant actual (requiere login y pertenencia)",
)
async def media_delete(
    empresa: Empresa = Depends(get_empresa_actual),
    current_user: User = Depends(get_current_user),
    blob_path: str = Path(..., description="Ruta lógica guardada en BD (URL-encoded)"),
):
    """
    Borra un blob del tenant. Idempotente: si no existe, responde 204 igualmente.
    """
    decoded = unquote(blob_path)
    expected_prefix = f"tenants/{empresa.id}/"
    if not decoded.startswith(expected_prefix):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Blob ajeno al tenant")

    try:
        delete_file(decoded)
    except Exception:
        # Mantener idempotencia y evitar filtrar existencia → retornamos 204 siempre
        pass

    return Response(status_code=status.HTTP_204_NO_CONTENT)
