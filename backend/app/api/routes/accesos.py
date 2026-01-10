# app/api/routes/accesos.py
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.logger import logger
from sqlalchemy.orm import Session
from uuid import UUID
from datetime import datetime
from typing import List, Optional

import re
from io import BytesIO
from urllib.parse import quote

from starlette.datastructures import UploadFile as StarletteUploadFile

from app.api.deps import get_db, get_empresa_actual, get_current_user
from app.models.empresa import Empresa
from app.models.user import User
from app.models.edificio import Edificio
from app.schemas.acceso import AccesoCreate, AccesoUpdate, AccesoRead, EstadoAcceso
from app.services.acceso_estado import sync_estado_temporal
from app.services.qr_utils import build_acceso_qr_value, build_operator_qr_url, build_qr_png_bytes
from app.services.meta_service import send_access_qr_whatsapp
from app.utils.phone import normalize_phone_for_storage, PhoneNumberError
from app.utils.utils import send_email
from app.services.media import upload_file
from app.core.config import settings
from app.core.settings_from_db import SettingsFromDB
from app.utils.datetime_tz import to_utc, convert_datetimes
from app import crud

router = APIRouter(prefix="/accesos", tags=["accesos"])

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
CTRL_RE = re.compile(r"[\x00-\x1F\x7F]")


def _clean_blob(s: str) -> str:
    return CTRL_RE.sub("", ANSI_RE.sub("", s or "")).strip()


@router.get("/", response_model=List[AccesoRead])
def buscar_accesos(
    db: Session = Depends(get_db),
    empresa: Empresa = Depends(get_empresa_actual),
    desde: Optional[datetime] = Query(None),
    hasta: Optional[datetime] = Query(None),
    edificio_id: Optional[UUID] = Query(None),
    estado: Optional[EstadoAcceso] = Query(None),
    q: Optional[str] = Query(None),
):
    tz_name = SettingsFromDB.get_empresa_timezone(db, empresa.id)
    desde_utc = to_utc(desde, tz_name)
    hasta_utc = to_utc(hasta, tz_name)

    accesos = crud.crud_acceso.search(
        db,
        empresa_id=empresa.id,
        desde=desde_utc,
        hasta=hasta_utc,
        edificio_id=edificio_id,
        estado=estado,
        texto=q,
    )

    res: List[AccesoRead] = []
    for a in accesos:
        # 🔁 sincroniza estado según la ventana temporal
        a = sync_estado_temporal(db, a)

        qr_value = build_acceso_qr_value(empresa, a)
        qr_url = build_operator_qr_url(empresa, qr_value=qr_value)
        out = AccesoRead.model_validate(convert_datetimes(a, tz_name))
        out.qr_value = qr_value
        out.qr_url_operador = qr_url
        res.append(out)
    return res


@router.post("/", response_model=AccesoRead, status_code=status.HTTP_201_CREATED)
def crear_acceso(
    acceso_in: AccesoCreate,
    db: Session = Depends(get_db),
    empresa: Empresa = Depends(get_empresa_actual),
    user: User = Depends(get_current_user),
):
    tz_name = SettingsFromDB.get_empresa_timezone(db, empresa.id)

    # normalizar teléfono si viene (autorizado)
    telefono = acceso_in.telefono
    if telefono:
        try:
            acceso_in.telefono = normalize_phone_for_storage(telefono, default_region="DO")
        except PhoneNumberError:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=[
                    {
                        "loc": ["body", "telefono"],
                        "msg": "PHONE_INVALID",
                        "type": "value_error.phone",
                    }
                ],
            )

    # si se quiere enviar directamente al autorizado, obligar a email o teléfono
    if acceso_in.enviar_autorizado and not acceso_in.email and not acceso_in.telefono:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=[
                {
                    "loc": ["body", "enviar_autorizado"],
                    "msg": "Debe indicarse email y/o teléfono para enviar al autorizado.",
                    "type": "value_error",
                }
            ],
        )

    # Normalizar fechas a UTC (considerando TZ de empresa)
    acceso_in.fecha_hora_entrada = to_utc(acceso_in.fecha_hora_entrada, tz_name)
    acceso_in.fecha_hora_salida = to_utc(acceso_in.fecha_hora_salida, tz_name)

    acceso = crud.crud_acceso.create(
        db,
        empresa_id=empresa.id,
        created_by=user.id,
        obj_in=acceso_in,
    )

    qr_value = build_acceso_qr_value(empresa, acceso)
    qr_url = build_operator_qr_url(empresa, qr_value=qr_value)
    qr_png = build_qr_png_bytes(qr_value)
    qr_cid = f"qr-acceso-{acceso.id}"

    # ===== nombre + descripción del edificio =====
    edificio_label = "-"
    if acceso.edificio_id:
        edificio = (
            db.query(Edificio)
            .filter(Edificio.id == acceso.edificio_id, Edificio.empresa_id == empresa.id)
            .first()
        )
        if edificio:
            if edificio.descripcion:
                edificio_label = f"{edificio.nombre} - {edificio.descripcion}"
            else:
                edificio_label = edificio.nombre
        else:
            # fallback por si no existe el edificio
            edificio_label = str(acceso.edificio_id)

    out = AccesoRead.model_validate(convert_datetimes(acceso, tz_name))
    out.qr_value = qr_value
    out.qr_url_operador = qr_url

    # mensaje de resumen
    resumen = (
        f"Acceso autorizado:\n"
        f"- Edificio: {edificio_label}\n"
        f"- Nombre: {acceso.nombre_completo}\n"
        f"- Documento: {acceso.numero_documento or '-'}\n"
        f"- Teléfono: {acceso.telefono or '-'}\n"
        f"- Email: {acceso.email or '-'}\n"
        f"- Entrada: {acceso.fecha_hora_entrada.isoformat()}\n"
        f"- Salida: {acceso.fecha_hora_salida.isoformat()}\n"
        f"- Acompañantes: {acceso.num_acompanantes}\n"
        f"- Matrícula: {acceso.matricula_vehiculo or '-'}\n\n"
    )

    # link público al QR para WhatsApp (autorizado y/o cuenta asociada); se genera lazy
    qr_public_link: Optional[str] = None

    def ensure_qr_public_link() -> Optional[str]:
        nonlocal qr_public_link
        if qr_public_link is not None:
            return qr_public_link

        try:
            uploadable = StarletteUploadFile(
                filename=f"qr-acceso-{acceso.id}.png",
                file=BytesIO(qr_png),
            )
            blob_name = upload_file(
                file=uploadable,
                empresa_id=str(empresa.id),
                is_logo=False,
                blob_name=f"{acceso.id}.png",
                is_public=True,
                content_type="image/png",
            )
            safe_blob = _clean_blob(blob_name)
            if safe_blob != blob_name:
                logger.warning("[ACCESOS] blob_name saneado: in=%r out=%r", blob_name, safe_blob)

            qr_public_link = (
                f"{settings.AZURE_STORAGE_CONECTION}"
                f"{settings.AZURE_STORAGE_PUBLIC_CONTAINER}/{safe_blob}"
            )
        except Exception as e:
            logger.error("[ACCESOS] Error generando link público del QR: %s", e)
            qr_public_link = None

        return qr_public_link

    # enviar email (y whatsapp) a la cuenta asociada a la dirección (si tiene email/teléfono)
    try:
        cuenta_email: Optional[str] = None
        cuenta_nombre: str = ""
        cuenta_telefono: Optional[str] = None

        # acceso.direccion -> Direccion; direccion.cuenta -> Cuenta
        if acceso.direccion and acceso.direccion.cuenta:
            cuenta = acceso.direccion.cuenta
            cuenta_email = getattr(cuenta, "email", None)
            cuenta_telefono = getattr(cuenta, "telefono", None)
            cuenta_nombre = (
                getattr(cuenta, "nombre", None)
                or getattr(cuenta, "razon_social", None)
                or ""
            )

        # EMAIL A LA CUENTA
        if cuenta_email:
            html_cuenta = f"""
            <p>Hola {cuenta_nombre or ''},</p>

            <p>Se ha creado una nueva gestión de acceso asociada a una de sus direcciones.</p>

            <p><strong>Resumen del acceso:</strong></p>
            <ul>
              <li><strong>Edificio:</strong> {edificio_label}</li>
              <li><strong>Visitante:</strong> {acceso.nombre_completo}</li>
              <li><strong>Documento:</strong> {acceso.numero_documento or '-'}</li>
              <li><strong>Teléfono visitante:</strong> {acceso.telefono or '-'}</li>
              <li><strong>Email visitante:</strong> {acceso.email or '-'}</li>
              <li><strong>Entrada prevista:</strong> {acceso.fecha_hora_entrada.isoformat()}</li>
              <li><strong>Salida prevista:</strong> {acceso.fecha_hora_salida.isoformat()}</li>
              <li><strong>Acompañantes:</strong> {acceso.num_acompanantes}</li>
              <li><strong>Matrícula vehículo:</strong> {acceso.matricula_vehiculo or '-'}</li>
            </ul>

            <p><strong>QR de acceso:</strong></p>
            <p>
              <img src="cid:{qr_cid}" alt="QR de acceso" width="220" height="220" />
            </p>

            <p>Este correo es informativo para que tenga constancia del acceso gestionado.</p>
            """

            send_email(
                email_to=cuenta_email,
                subject=f"Nueva gestión de acceso en {edificio_label}",
                html_content=html_cuenta,
                db=db,
                empresa_id=empresa.id,
                inline_images=[
                    {
                        "cid": qr_cid,
                        "filename": f"qr-acceso-{acceso.id}.png",
                        "content_type": "image/png",
                        "data": qr_png,
                    }
                ],
            )

        # WHATSAPP A LA CUENTA (si tiene teléfono)
        if cuenta_telefono:
            try:
                # si el teléfono de la cuenta no está normalizado, intentamos normalizarlo
                try:
                    cuenta_telefono_envio = normalize_phone_for_storage(
                        cuenta_telefono, default_region="DO"
                    )
                except PhoneNumberError:
                    logger.warning(
                        "[ACCESOS] Teléfono de cuenta inválido para WhatsApp: %r",
                        cuenta_telefono,
                    )
                    cuenta_telefono_envio = None

                if cuenta_telefono_envio:
                    qr_link = ensure_qr_public_link()
                    if qr_link:
                        send_access_qr_whatsapp(
                            empresa=empresa,
                            to=cuenta_telefono_envio,
                            message=resumen,
                            image_link=qr_link,
                            template_params={
                                "edificio": edificio_label,
                                "nombre": acceso.nombre_completo,
                                "documento": acceso.numero_documento or "-",
                                "telefono": acceso.telefono or "-",
                                "email": acceso.email or "-",
                                "entrada": acceso.fecha_hora_entrada.isoformat(),
                                "salida": acceso.fecha_hora_salida.isoformat(),
                                "acompanantes": str(acceso.num_acompanantes or 0),
                                "matricula": acceso.matricula_vehiculo or "-",
                            },
                        )
            except Exception as e:
                # no rompemos el flujo si falla el whatsapp a la cuenta
                logger.error("[ACCESOS] Error enviando WhatsApp a la cuenta: %s", e)

    except Exception as e:
        # No romper la creación del acceso si el email/whatsapp a la cuenta falla
        logger.warning(
            "[ACCESOS] Error en notificación a la cuenta de la dirección: %r",
            e,
        )

    # siempre se lo mostramos al operador (devuelto en la respuesta)
    # opcionalmente enviamos al autorizado
    if acceso.enviar_autorizado:
        # email al autorizado
        if acceso.email:
            html = f"""
            <p><strong>Acceso autorizado:</strong></p>
            <ul>
              <li><strong>Edificio:</strong> {edificio_label}</li>
              <li><strong>Nombre:</strong> {acceso.nombre_completo}</li>
              <li><strong>Documento:</strong> {acceso.numero_documento or '-'}</li>
              <li><strong>Teléfono:</strong> {acceso.telefono or '-'}</li>
              <li><strong>Email:</strong> {acceso.email or '-'}</li>
              <li><strong>Entrada:</strong> {acceso.fecha_hora_entrada.isoformat()}</li>
              <li><strong>Salida:</strong> {acceso.fecha_hora_salida.isoformat()}</li>
              <li><strong>Acompañantes:</strong> {acceso.num_acompanantes}</li>
              <li><strong>Matrícula:</strong> {acceso.matricula_vehiculo or '-'}</li>
            </ul>

            <p><strong>QR de acceso:</strong></p>
            <p>
              <img src="cid:{qr_cid}" alt="QR de acceso" width="220" height="220" />
            </p>
            """
            send_email(
                email_to=acceso.email,
                subject="Acceso autorizado al edificio {}".format(edificio_label),
                html_content=html,
                db=db,
                empresa_id=empresa.id,
                inline_images=[
                    {
                        "cid": qr_cid,
                        "filename": f"qr-acceso-{acceso.id}.png",
                        "content_type": "image/png",
                        "data": qr_png,
                    }
                ],
            )

        # whatsapp al autorizado
        if acceso.telefono:
            try:
                qr_link = ensure_qr_public_link()
                if qr_link:
                    send_access_qr_whatsapp(
                        empresa=empresa,
                        to=acceso.telefono,
                        message=resumen,
                        image_link=qr_link,  # <-- link público al QR
                        template_params={
                            "edificio": edificio_label,
                            "nombre": acceso.nombre_completo,
                            "documento": acceso.numero_documento or "-",
                            "telefono": acceso.telefono or "-",
                            "email": acceso.email or "-",
                            "entrada": acceso.fecha_hora_entrada.isoformat(),
                            "salida": acceso.fecha_hora_salida.isoformat(),
                            "acompanantes": str(acceso.num_acompanantes or 0),
                            "matricula": acceso.matricula_vehiculo or "-",
                        },
                    )
            except Exception as e:
                logger.error("Error creación whatsapp%s", e)
                # no rompemos la creación del acceso por un fallo externo
                pass

    return out


@router.get("/{acceso_id}", response_model=AccesoRead)
def obtener_acceso(
    acceso_id: UUID,
    db: Session = Depends(get_db),
    empresa: Empresa = Depends(get_empresa_actual),
):
    acceso = crud.crud_acceso.get(db, acceso_id, empresa.id)
    if not acceso:
        raise HTTPException(status_code=404, detail="Acceso no encontrado")

    acceso = sync_estado_temporal(db, acceso)
    tz_name = SettingsFromDB.get_empresa_timezone(db, empresa.id)

    qr_value = build_acceso_qr_value(empresa, acceso)
    qr_url = build_operator_qr_url(empresa, qr_value=qr_value)
    out = AccesoRead.model_validate(convert_datetimes(acceso, tz_name))
    out.qr_value = qr_value
    out.qr_url_operador = qr_url
    return out


@router.patch("/{acceso_id}", response_model=AccesoRead)
def actualizar_acceso(
    acceso_id: UUID,
    acceso_in: AccesoUpdate,
    db: Session = Depends(get_db),
    empresa: Empresa = Depends(get_empresa_actual),
    user: User = Depends(get_current_user),
):
    tz_name = SettingsFromDB.get_empresa_timezone(db, empresa.id)
    acceso = crud.crud_acceso.get(db, acceso_id, empresa.id)
    if not acceso:
        raise HTTPException(status_code=404, detail="Acceso no encontrado")

    # si se actualiza estado o datos, marcamos managed_by
    acceso_in.managed_by = user.id
    acceso_in.fecha_hora_entrada = to_utc(acceso_in.fecha_hora_entrada, tz_name)
    acceso_in.fecha_hora_salida = to_utc(acceso_in.fecha_hora_salida, tz_name)
    acceso = crud.crud_acceso.update(db, acceso, acceso_in)

    qr_value = build_acceso_qr_value(empresa, acceso)
    qr_url = build_operator_qr_url(empresa, qr_value=qr_value)
    out = AccesoRead.model_validate(convert_datetimes(acceso, tz_name))
    out.qr_value = qr_value
    out.qr_url_operador = qr_url
    return out


@router.post("/{acceso_id}/cancelar", response_model=AccesoRead)
def cancelar_acceso(
    acceso_id: UUID,
    db: Session = Depends(get_db),
    current_empresa: Empresa = Depends(get_empresa_actual),
):
    acceso = crud.crud_acceso.get(db, acceso_id, current_empresa.id)
    if not acceso or acceso.empresa_id != current_empresa.id:
        raise HTTPException(status_code=404, detail="Acceso no encontrado")

    acceso.estado = EstadoAcceso.cancelado  # tu enum
    db.add(acceso)
    db.commit()
    db.refresh(acceso)
    tz_name = SettingsFromDB.get_empresa_timezone(db, current_empresa.id)
    return AccesoRead.model_validate(convert_datetimes(acceso, tz_name))


@router.delete("/{acceso_id}", status_code=status.HTTP_204_NO_CONTENT)
def borrar_acceso(
    acceso_id: UUID,
    db: Session = Depends(get_db),
    empresa: Empresa = Depends(get_empresa_actual),
):
    acceso = crud.crud_acceso.remove(db, acceso_id, empresa.id)
    if not acceso:
        raise HTTPException(status_code=404, detail="Acceso no encontrado")
    return None
