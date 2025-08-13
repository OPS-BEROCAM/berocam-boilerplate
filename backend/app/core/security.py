# app/core/security.py
"""
Utilidades de seguridad (sin Passlib):
- Hashing de contraseñas con bcrypt nativo ($2b$).
- Verificación con "rehash automático" cuando baja el cost configurado.
- Creación de tokens JWT (HS256).
- Helper para comprobar si un usuario es admin.

Diseño:
- Eliminamos la dependencia de 'passlib' y, por tanto, cualquier aviso por el módulo 'crypt'.
- Parametriza el cost (rounds) vía settings.BCRYPT_ROUNDS (por defecto 12).
- JWT usa settings.SECRET_KEY y, opcionalmente, ACCESS_TOKEN_EXPIRE_MINUTES, PROJECT_NAME (iss) y JWT_AUDIENCE (aud).

NOTA de migración:
- Este módulo verifica **solo hashes bcrypt** (prefijos $2b$/$2a$).
- Si tienes usuarios con hashes legacy (pbkdf2, sha512_crypt, etc.), necesitarás
  un verificador dual temporal en tu endpoint de login para rehashearlos a bcrypt
  en el primer inicio de sesión, o forzar reset de contraseña.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import bcrypt
import jwt
from sqlalchemy.orm import Session

# Importa tus modelos reales
from app.models import User, Role  # Asegúrate de que existan estos modelos
from app.core.config import settings

# --------------------------
# Configuración de bcrypt
# --------------------------
# Cost (log_rounds). 12 es un buen equilibrio; sube si tu HW lo soporta.
DESIRED_BCRYPT_ROUNDS: int = int(getattr(settings, "BCRYPT_ROUNDS", 12))


def _bcrypt_cost_from_hash(hashed: str) -> Optional[int]:
    """
    Extrae el cost (rounds) de un hash bcrypt "$2b$12$...".
    Devuelve None si el formato no es válido.
    """
    try:
        return int(hashed.split("$")[2])
    except Exception:
        return None


def get_password_hash(password: str, rounds: Optional[int] = None) -> str:
    """
    Genera el hash de una contraseña usando bcrypt ($2b$).
    """
    cost = int(rounds or DESIRED_BCRYPT_ROUNDS)
    salt = bcrypt.gensalt(rounds=cost)
    hashed = bcrypt.hashpw(password.encode("utf-8"), salt)
    return hashed.decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    Verifica una contraseña frente a su hash bcrypt. Devuelve True/False.
    """
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))
    except ValueError:
        # formato de hash inválido
        return False


def verify_password_and_upgrade(session: Session, user: User, plain_password: str) -> bool:
    """
    Verifica la contraseña y, si el hash del usuario tiene un cost inferior al deseado,
    recalcula el hash con DESIRED_BCRYPT_ROUNDS y lo persiste.

    Importante:
    - Realiza session.commit() si rehashea.
    """
    if not verify_password(plain_password, user.hashed_password):
        return False

    current_cost = _bcrypt_cost_from_hash(user.hashed_password)
    if current_cost is not None and current_cost < DESIRED_BCRYPT_ROUNDS:
        user.hashed_password = get_password_hash(plain_password, rounds=DESIRED_BCRYPT_ROUNDS)
        session.add(user)
        session.commit()
    return True


# --------------------------
# Configuración de JWT
# --------------------------
ALGORITHM = "HS256"


def create_access_token(
    subject: str | Any,
    expires_delta: Optional[timedelta] = None,
    *,
    extra_claims: Optional[dict] = None,
) -> str:
    """
    Crea un JWT firmado con HS256.

    Args:
        subject: identificador del sujeto (e.g., user_id).
        expires_delta: duración del token. Si None, usa settings.ACCESS_TOKEN_EXPIRE_MINUTES.
        extra_claims: claims extra opcionales (se fusionan).

    Returns:
        str: token JWT.
    """
    exp = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=getattr(settings, "ACCESS_TOKEN_EXPIRE_MINUTES", 60))
    )
    claims = {"sub": str(subject), "exp": exp}

    # opcionales si existen en settings
    iss = getattr(settings, "PROJECT_NAME", None)
    aud = getattr(settings, "JWT_AUDIENCE", None)
    if iss:
        claims["iss"] = iss
    if aud:
        claims["aud"] = aud
    if extra_claims:
        claims.update(extra_claims)

    return jwt.encode(claims, settings.SECRET_KEY, algorithm=ALGORITHM)


def is_admin(user: User, session: Session) -> bool:
    """
    Comprueba si el usuario tiene rol 'admin'.

    Optimización:
    - Si el modelo User tiene relación 'role' ya cargada, la usa.
    - Si no, consulta por role_id.
    """
    # camino rápido si tienes relación cargada
    role_obj = getattr(user, "role", None)
    if role_obj is not None:
        return getattr(role_obj, "name", None) == "admin"

    # fallback: consulta por role_id
    if not getattr(user, "role_id", None):
        return False

    from sqlalchemy import select
    role = session.execute(select(Role).where(Role.id == user.role_id)).scalar_one_or_none()
    return role is not None and role.name == "admin"


# ============================
#  Migración legacy (opcional)
# ============================
# Si conservas usuarios con hashes NO-bcrypt (p.ej. "pbkdf2_sha256$..."),
# crea en tu endpoint de login una verificación dual:
#
# 1) Si hash empieza por "$2" -> usa verify_password().
# 2) Si es legacy -> verifica con tu rutina legacy (o Passlib temporalmente SOLO aquí).
#    Si coincide, rehash:
#       user.hashed_password = get_password_hash(plain)
#       session.add(user); session.commit()
#
# Tras 1-2 semanas, cuando todos los activos estén en bcrypt, elimina el verificador legacy.
