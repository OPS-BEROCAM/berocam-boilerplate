from __future__ import annotations

from sqlalchemy.exc import IntegrityError

from app.core.db import SessionLocal
from app.crud import crud_llm_function
from app.schemas.llm_function import LlmFunctionCreate
from app.utils.logger import logger


LLM_FUNCTION_SEED: list[LlmFunctionCreate] = [
    LlmFunctionCreate(
        code="autoregistro",
        name="Autoregistro",
        description="Permite autoregistro con creacion de cuenta y direccion.",
        category="registro",
        is_active=True,
    ),
]


def seed_llm_functions() -> None:
    try:
        with SessionLocal() as db:
            for fn in LLM_FUNCTION_SEED:
                existing = crud_llm_function.get_by_code(db, code=fn.code)
                if existing:
                    continue
                try:
                    crud_llm_function.create(db, obj_in=fn)
                    logger.info(
                        "Seed llm_function creada",
                        extra={"code": fn.code},
                    )
                except IntegrityError:
                    db.rollback()
    except Exception:
        logger.exception("Error cargando seed de llm_function")
