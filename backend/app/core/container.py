from __future__ import annotations

from functools import lru_cache

from app.crud import crud_workflow
from app.services.workflow import WorkflowService
from app.core.seed.workflow import seed_workflow
from app.core.seed.llm_functions import seed_llm_functions


@lru_cache(maxsize=1)
def get_workflow_service() -> WorkflowService:
    """
    Devuelve un singleton de WorkflowService por proceso.
    Importante: NO hace seed aquí (para evitar side-effects en imports).
    """
    return WorkflowService(crud_workflow)


def bootstrap() -> None:
    """
    Inicialización explícita del proceso:
    - carga seed en memoria
    - asegura que el service singleton está creado
    """
    seed_workflow()
    seed_llm_functions()
    get_workflow_service()
