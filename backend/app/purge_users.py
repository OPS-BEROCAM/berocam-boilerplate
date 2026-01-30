#!/usr/bin/env python3
"""
Limpia el histórico de usuarios SIN borrar la fila del usuario.
Acciones por usuario:
- Borra sesiones de chat (ChatSession) y sus mensajes.
- Borra estados de sesión (SessionState).
- Borra órdenes de servicio del usuario.
- Borra direcciones y cuentas asociadas, conservando la(s) cuenta(s) principal(es).

Por defecto es dry-run (rollback). Usa --force para aplicar.
"""

import argparse
import logging
from typing import Iterable
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import engine
from app.models import (
    ChatSession,
    Cuenta,
    Direccion,
    OrdenServicio,
    SessionState,
    User,
    Contacto,
    Empresa,
    Acceso,
)
from app.models.cuota import CuotaComunidad, CuotaComunidadLinea


def _valid_uuid_list(raw: Iterable[UUID]) -> list[UUID]:
    return [u for u in raw if u]


def purge_user(session: Session, user: User) -> dict[str, int]:
    summary = {
        "ordenes": 0,
        "chatsessions": 0,
        "session_states": 0,
        "direcciones": 0,
        "cuentas_borradas": 0,
        "cuentas_conservadas": 0,
        "cuentas_promovidas": 0,
    }

    # 1) Órdenes del usuario (detalles/asignaciones se borran por cascade)
    orders = list(session.scalars(select(OrdenServicio).where(OrdenServicio.user_id == user.id)))
    summary["ordenes"] += len(orders)
    for order in orders:
        session.delete(order)

    # 2) Sesiones de chat del usuario
    chats = list(session.scalars(select(ChatSession).where(ChatSession.user_id == user.id)))
    summary["chatsessions"] += len(chats)
    for chat in chats:
        session.delete(chat)

    # 3) Estados de sesión (snapshot LangGraph)
    deleted_states = session.execute(delete(SessionState).where(SessionState.user_id == user.id))
    summary["session_states"] += deleted_states.rowcount or 0

    # 4) Cuentas asociadas via contactos; conservar las principales
    cuentas = list(
        session.scalars(
            select(Cuenta)
            .join(Contacto, Contacto.cuenta_id == Cuenta.id)
            .where(Contacto.user_id == user.id)
            .distinct()
        )
    )
    principales = [c for c in cuentas if getattr(c, "is_principal", False)]
    otras = [c for c in cuentas if c not in principales]
    if not principales and cuentas:
        fallback = cuentas[0]
        fallback.is_principal = True
        principales.append(fallback)
        otras = [c for c in cuentas if c not in principales]
        summary["cuentas_promovidas"] += 1
        logging.info(
            "Promovida a principal la cuenta %s del usuario %s",
            getattr(fallback, "id", None),
            getattr(user, "email", None) or user.id,
        )
    summary["cuentas_conservadas"] += len(principales)

    if otras:
        cuenta_ids = [c.id for c in otras]
        dir_ids = list(session.scalars(select(Direccion.id).where(Direccion.cuenta_id.in_(cuenta_ids))))

        if dir_ids:
            # Borrar dependencias que referencian direcciones
            session.execute(delete(Acceso).where(Acceso.direccion_id.in_(dir_ids)))

            cuota_ids = list(session.scalars(select(CuotaComunidad.id).where(CuotaComunidad.direccion_id.in_(dir_ids))))
            if cuota_ids:
                session.execute(delete(CuotaComunidadLinea).where(CuotaComunidadLinea.cuota_id.in_(cuota_ids)))
                session.execute(delete(CuotaComunidad).where(CuotaComunidad.id.in_(cuota_ids)))

            deleted_dirs = session.execute(delete(Direccion).where(Direccion.id.in_(dir_ids)))
            summary["direcciones"] += deleted_dirs.rowcount or 0

        for cuenta in otras:
            session.delete(cuenta)
        summary["cuentas_borradas"] += len(otras)

    session.flush()
    return summary


def get_target_users(session: Session, empresa_id: UUID | None, keep_ids: set[UUID], keep_emails: set[str]) -> list[User]:
    stmt = select(User)
    if empresa_id:
        stmt = stmt.where(User.empresa_id == empresa_id)
    if keep_ids:
        stmt = stmt.where(~User.id.in_(keep_ids))
    if keep_emails:
        stmt = stmt.where(~User.email.in_(keep_emails))
    return list(session.scalars(stmt).all())


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Limpia histórico de usuarios sin borrar el usuario")
    p.add_argument("--empresa-dominio", type=str, default=None, help="Limita a una empresa por dominio (campo empresa.dominio)")
    p.add_argument("--keep-id", action="append", type=UUID, default=[], help="IDs de usuario a conservar (repetible)")
    p.add_argument("--keep-email", action="append", default=[], help="Emails a conservar (repetible)")
    p.add_argument("--force", action="store_true", help="Confirma cambios. Sin esto es dry-run (rollback).")
    p.add_argument("--log-level", default="INFO", help="Nivel de log (INFO por defecto)")
    return p.parse_args()


def resolve_empresa_id(session: Session, dominio: str | None) -> UUID | None:
    if not dominio:
        return None
    empresa = session.scalar(select(Empresa).where(Empresa.dominio == dominio))
    if not empresa:
        raise SystemExit(f"No se encontró empresa con dominio='{dominio}'")
    return empresa.id


def main() -> None:
    args = parse_args()
    logging.basicConfig(level=getattr(logging, args.log_level.upper(), logging.INFO), format="%(levelname)s %(message)s")

    keep_ids = set(_valid_uuid_list(args.keep_id))
    keep_emails = {e for e in args.keep_email if e}
    if getattr(settings, "FIRST_SUPERUSER", None):
        keep_emails.add(settings.FIRST_SUPERUSER)

    logging.info("Excluyendo IDs: %s", [str(i) for i in keep_ids])
    logging.info("Excluyendo emails: %s", sorted(keep_emails))

    totals = {
        "ordenes": 0,
        "chatsessions": 0,
        "session_states": 0,
        "direcciones": 0,
        "cuentas_borradas": 0,
        "cuentas_conservadas": 0,
        "cuentas_promovidas": 0,
        "usuarios_procesados": 0,
    }

    with Session(engine) as session:
        empresa_id = resolve_empresa_id(session, args.empresa_dominio)
        users = get_target_users(session, empresa_id, keep_ids, keep_emails)
        if not users:
            logging.info("No hay usuarios que procesar con los filtros dados.")
            return

        logging.info("Usuarios objetivo: %d", len(users))

        for user in users:
            summary = purge_user(session, user)
            for k, v in summary.items():
                totals[k] += v
            totals["usuarios_procesados"] += 1

        if args.force:
            session.commit()
            logging.info("Cambios aplicados.")
        else:
            session.rollback()
            logging.info("Dry-run completado, rollback ejecutado (no se borró nada). Añade --force para aplicar.")

    logging.info("Resumen: %s", totals)


if __name__ == "__main__":
    main()
