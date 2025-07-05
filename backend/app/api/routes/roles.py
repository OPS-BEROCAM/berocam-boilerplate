import uuid
from typing import Any
from fastapi import APIRouter, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, SessionDep
from app.models import Role
from app.schemas import RoleRead

router = APIRouter(prefix="/roles", tags=["roles"])


@router.get("/", response_model=list[RoleRead])
def get_roles(session: SessionDep) -> list[RoleRead]:
    """
    Listar todos los roles disponibles.
    """
    stmt = select(Role)
    roles = session.execute(stmt).scalars().all()
    return [RoleRead.model_validate(r) for r in roles]

 