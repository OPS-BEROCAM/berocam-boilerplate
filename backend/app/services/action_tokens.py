from datetime import datetime, timedelta, timezone
from typing import Literal, Optional
import jwt

from app.core.config import settings

ActionType = Literal["confirm", "cancel", "modify"]

# Helper para firmar y verificar tokens de acción
# (CONFIRM / CANCEL / MODIFY). Link clicable seguro en el email.
def create_action_token(
    *,
    user_id: str,
    empresa_id: str,
    orden_id: str,
    dominio: str,
    action: ActionType,
    expires_minutes: int = 60 * 24,  # 24h,
    ev_id:str
) -> str:
    now = datetime.now(timezone.utc)
    exp = now + timedelta(minutes=expires_minutes)
    payload = {
        "sub": str(user_id),
        "empresa_id": str(empresa_id),
        "orden_id": str(orden_id),
        "dominio": dominio,
        "action": action,
        "nbf": now,
        "exp": exp,
        "ev_id": str(ev_id)
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm="HS256")

def verify_action_token(token: str) -> Optional[dict]:
    try:
        data = jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])
        return data
    except Exception:
        return None