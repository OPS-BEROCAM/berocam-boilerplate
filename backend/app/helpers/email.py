# app/helpers/email.py
from __future__ import annotations

from typing import Iterable, Optional
from sqlalchemy.orm import Session
from sqlalchemy import select, func

from app.utils.logger import logger

# Modelos
from app.models.user import User
from app.models.role import Role

from app.utils.utils import send_email, generate_new_service_email

# === util interno para resolver la columna "nombre del rol" (name) ===
def _role_name_col():
    for attr in "name":
        if hasattr(Role, attr):
            return getattr(Role, attr)
    return getattr(Role, "name")


def _get_operador_emails(db: Session, empresa_id) -> list[str]:
    """
    Obtiene emails de TODOS los usuarios activos de la empresa cuyo role_id corresponde
    a un rol con nombre 'operador'.
    """
    role_name_col = _role_name_col()

    # 1) Identificar IDs de roles "operador"
    role_ids = db.scalars(
        select(Role.id).where(func.lower(role_name_col).like("%operador%"))
    ).all()

    # 2) Emails de usuarios de la empresa con esos role_id
    emails = db.scalars(
        select(User.email).where(
            getattr(User, "empresa_id") == empresa_id,
            getattr(User, "is_active") == True,   # noqa: E712
            getattr(User, "email").is_not(None),
            getattr(User, "role_id").in_(role_ids),
        )
    ).all()

    # 3) Dedupe y limpieza
    out, seen = [], set()
    for e in emails:
        if not e:
            continue
        el = e.strip().lower()
        if el and el not in seen:
            seen.add(el)
            out.append(e.strip())
    return out


# Pipeline de email: generate_new_service_email + send_email
def notify_operadores_orden_creada(db: Session, orden, order_number, echo: Optional[dict] = None) -> int:
    """
    Envía un email a TODOS los operadores de la empresa cuando se crea una orden.
    Usa tu plantilla actual (generate_new_service_email). Devuelve nº de correos.
    """
    try:
        empresa_id = getattr(orden, "empresa_id", None)
        if not empresa_id:
            logger.warning("notify_operadores_orden_creada: orden sin empresa_id")
            return 0

        # Texto como el que montabas en la tool
        if echo:
            logger.info("ECHO CONTENIDO: %s", echo)
            ord_info = echo.get("orden", {}) or {}
            cuenta_info = echo.get("cuenta", {}) or {}
            dir_info = echo.get("direccion", {}) or {}
            asig_info = echo.get("asignacion", {}) or {}

            nombre_cuenta = " ".join(
                x
                for x in [
                    cuenta_info.get("nombre") or "",
                    cuenta_info.get("apellido_1") or "",
                    cuenta_info.get("apellido_2") or "",
                ]
                if x
            ).strip() or "cuenta sin nombre"

            direccion_str = (
                dir_info.get("etiqueta")
                or " ".join(
                    x
                    for x in [
                        dir_info.get("calle") or "",
                        str(dir_info.get("numero_calle") or "").strip(),
                    ]
                    if x
                )
                or "dirección sin datos"
            )

            texto_servicio = (
                f"Orden {order_number} registrada para {nombre_cuenta}. "
                f"Programado: {asig_info.get('fecha', '')} {asig_info.get('hora_inicio', '')}. "
                f"Dirección: {direccion_str}."
            ).strip()

        else:
            texto_servicio = f"Orden {order_number} / {getattr(orden, 'id', '')} registrada."

        operadores = _get_operador_emails(db, empresa_id)
        if not operadores:
            logger.info("No hay operadores con email en empresa_id=%s", empresa_id)
            return 0

        enviados = 0
        for email_to in operadores:
            try:
                email_data = generate_new_service_email(
                    email_to=email_to,
                    texto_servicio=texto_servicio,
                )
                send_email(
                    email_to=email_to,
                    subject="Registro de solicitud de Servicio",
                    html_content=email_data.html_content,
                    db=db,
                    empresa_id=empresa_id,
                )
                enviados += 1
            except Exception:
                logger.exception("Fallo enviando email a operador %s", email_to)

        logger.info("Notificación a operadores completada: %s correos enviados.", enviados)
        return enviados
    except Exception:
        logger.exception("notify_operadores_orden_creada: error inesperado")
        return 0
