from __future__ import annotations

from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.crud import (
    crud_cuota,
    crud_cuenta,
    crud_direccion,
    crud_usuario_canal,
    get_user_by_email,
)
from app.models import ChatSession, SessionState, User, Cuenta, Contacto, UsuarioCanal
from app.utils.logger import logger
from app.utils.phone import normalize_phone_for_storage, PhoneNumberError

DEFAULT_PHONE_REGIONS = ["ES", "DO"]


def purge_user_by_canal_id(db: Session, empresa_id: UUID, canal_id: str) -> User:
    """
    Elimina un usuario y todos sus datos asociados a partir de un canal_id.
    Resolución:
      1) Busca UsuarioCanal por empresa+canal_id (independiente de canal).
      2) Si no existe, busca usuario por email (canal_id).

    Pasos de borrado:
      - Direcciones de todas las cuentas del usuario.
      - Cuentas (con sus contactos/direcciones en cascada).
      - UsuarioCanal vinculados en la empresa.
      - Usuario.
    """
    if not canal_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="canal_id es requerido",
        )

    canal_id = canal_id.strip()
    logger.info("[PURGE_USER] Init canal_id=%s empresa_id=%s", canal_id, empresa_id)
    uc = crud_usuario_canal.find_by_canal_id(
        db, empresa_id=empresa_id, canal_id=canal_id, include_inactivos=False
    )
    user: User | None = uc.user if uc else None

    # Normaliza el canal_id como teléfono en varias regiones para resolver por teléfono_contacto/cuenta.telefono
    phone_norms: set[str] = set()
    for region in DEFAULT_PHONE_REGIONS:
        try:
            pn = normalize_phone_for_storage(canal_id, default_region=region)
            if pn:
                phone_norms.add(pn)
        except PhoneNumberError:
            continue
    # sin prefijo +, solo dígitos del canal_id (por si se guardó crudo)
    digits = "".join(ch for ch in canal_id if ch.isdigit())
    if digits:
        phone_norms.add(digits)

    if user is None:
        email_lookup = canal_id.lower()
        user = get_user_by_email(session=db, email=email_lookup, empresa_id=empresa_id)

    if user is None and phone_norms:
        user = (
            db.query(User)
            .filter(User.telefono_contacto.in_(phone_norms), User.empresa_id == empresa_id)
            .first()
        )
        if user:
            logger.info(
                "[PURGE_USER] Resolved by user.telefono_contacto phone_norms=%s user_id=%s",
                list(phone_norms),
                user.id,
            )

    if user is None and phone_norms:
        contacto = (
            db.query(Contacto)
            .join(Cuenta, Contacto.cuenta_id == Cuenta.id)
            .filter(
                Cuenta.empresa_id == empresa_id,
                Cuenta.telefono.in_(phone_norms),
            )
            .first()
        )
        if contacto:
            user = contacto.user
            logger.info(
                "[PURGE_USER] Resolved by cuenta.telefono phone_norms=%s user_id=%s contacto_id=%s",
                list(phone_norms),
                user.id if user else None,
                contacto.id,
            )

    if user is None:
        logger.warning("[PURGE_USER] No user found canal_id=%s empresa_id=%s", canal_id, empresa_id)
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Usuario no encontrado para ese canal_id",
        )

    # Construye lista de usuarios a eliminar: el resuelto + cualquiera con mismo telefono_contacto/canal_id
    users_to_delete: list[User] = []
    seen_ids: set[UUID] = set()

    def _add_user(u: User | None, reason: str):
        if not u or u.id in seen_ids:
            return
        seen_ids.add(u.id)
        users_to_delete.append(u)
        logger.info("[PURGE_USER] Will delete user_id=%s (%s)", u.id, reason)

    _add_user(user, "resolved")

    # Otros usuarios con mismo canal_id en usuario_canal (activo o no)
    uc_matches = (
        db.query(UsuarioCanal)
        .filter(
            UsuarioCanal.empresa_id == empresa_id,
            UsuarioCanal.canal_id == canal_id,
        )
        .all()
    )
    for uc_match in uc_matches:
        _add_user(uc_match.user, "match_usuario_canal_same_canal_id")

    # Usuarios con telefono_contacto coincidente
    if phone_norms:
        otros = (
            db.query(User)
            .filter(
                User.telefono_contacto.in_(phone_norms),
                User.empresa_id == empresa_id,
            )
            .all()
        )
        for u2 in otros:
            _add_user(u2, "match_telefono_contacto")

    # Borrado para cada usuario localizado
    logger.info("[PURGE_USER] Starting delete loop users_count=%d canal_id=%s", len(users_to_delete), canal_id)
    for u in users_to_delete:
        logger.info("[PURGE_USER] Deleting user_id=%s canal_id=%s", u.id, canal_id)
        # 0) Sesiones de chat + mensajes (cascade) + session_state
        chat_sessions = (
            db.query(ChatSession)
            .filter(ChatSession.user_id == u.id, ChatSession.empresa_id == empresa_id)
            .all()
        )
        session_ids = [cs.id for cs in chat_sessions]
        for cs in chat_sessions:
            logger.info("[PURGE_USER] Deleting chat_session_id=%s", cs.id)
            db.delete(cs)
        logger.info(
            "[PURGE_USER] Deleted %d chat_sessions (and messages via cascade) for user_id=%s",
            len(session_ids),
            u.id,
        )
        if session_ids:
            deleted_states = (
                db.query(SessionState)
                .filter(SessionState.session_id.in_(session_ids))
                .delete(synchronize_session=False)
            )
            logger.info("[PURGE_USER] Deleted %d session_state rows by session_id", deleted_states)
        deleted_states_by_user = (
            db.query(SessionState)
            .filter(SessionState.user_id == u.id)
            .delete(synchronize_session=False)
        )
        if deleted_states_by_user:
            logger.info(
                "[PURGE_USER] Deleted %d session_state rows by user_id=%s",
                deleted_states_by_user,
                u.id,
            )

        # 1) Direcciones y cuentas
        cuentas = crud_cuenta.get_multi_by_user_id(db, u.id, empresa_id)
        logger.info("[PURGE_USER] Found %d cuentas for user_id=%s", len(cuentas), u.id)
        for cuenta in cuentas:
            cuotas_eliminadas = crud_cuota.remove_by_cuenta(
                db, cuenta_id=cuenta.id, empresa_id=empresa_id
            )
            logger.info(
                "[PURGE_USER] Deleted %d cuotas_comunidad for cuenta_id=%s",
                cuotas_eliminadas,
                cuenta.id,
            )
            direcciones = crud_direccion.get_multi_by_cuenta(db, cuenta.id, empresa_id)
            logger.info(
                "[PURGE_USER] Deleting %d direcciones for cuenta_id=%s", len(direcciones), cuenta.id
            )
            for direccion in direcciones:
                crud_direccion.remove(db, direccion.id)
            logger.info("[PURGE_USER] Deleting cuenta_id=%s", cuenta.id)
            crud_cuenta.remove(db, cuenta)

        # 2) UsuarioCanal de la empresa
        for canal in crud_usuario_canal.get_by_user(db, u.id, include_inactivos=True):
            if canal.empresa_id == empresa_id:
                logger.info(
                    "[PURGE_USER] Deleting usuario_canal_id=%s canal=%s canal_id=%s",
                    canal.id,
                    canal.canal,
                    canal.canal_id,
                )
                crud_usuario_canal.remove(db, canal.id)

        # 3) Usuario
        logger.info("[PURGE_USER] Deleting user_id=%s", u.id)
        db.delete(u)

    db.commit()
    return user
