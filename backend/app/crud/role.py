import uuid
from sqlalchemy.orm import Session
from sqlalchemy import select
from app.models import Role  # Asegúrate de que Role está definido con Declarative Base

def get_default_role(session: Session, role_name: str = "cliente") -> uuid.UUID:
    stmt = select(Role).where(Role.name == role_name)
    role = session.execute(stmt).scalars().first()
    if not role:
        raise ValueError(f"No se encontró el rol por defecto: {role_name}")
    return role.id
