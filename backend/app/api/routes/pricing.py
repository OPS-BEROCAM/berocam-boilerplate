# app/api/endpoints/pricing.py
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Path
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_empresa_actual
from app.pricing_ast_v2.service_pricing_compiler import (
    rebuild_pricing_for_servicio,
)
from app.services.llm_pricing_client import PricingLLMClient

router = APIRouter(
    prefix="/servicios",
    tags=["pricing"],
)


def get_pricing_llm_client() -> PricingLLMClient:
    """
    Dependency de FastAPI para inyectar el cliente LLM de pricing.

    Aquí puedes parametrizar modelo, etc., si lo necesitas.
    """
    # Ejemplo simple: un único modelo por defecto
    return PricingLLMClient()


@router.post("/{servicio_id}/rebuild_pricing")
def rebuild_pricing_endpoint(
    servicio_id: UUID = Path(..., description="ID del servicio (svc_id)"),
    db: Session = Depends(get_db),
    empresa=Depends(get_empresa_actual),
    llm_client: PricingLLMClient = Depends(get_pricing_llm_client),
):
    """
    Recompila las reglas de pricing de un servicio:

    - Para cada OpcionServicio con regla_precio:
        • genera/actualiza pricing_formula_ast (+version),
    - Genera/actualiza Servicio.pricing_params (+version).

    Devuelve un resumen con:
    - estado por opción,
    - estado de pricing_params.
    """
    try:
        result = rebuild_pricing_for_servicio(
            db=db,
            empresa_id=str(empresa.id),
            servicio_id=str(servicio_id),
            llm_client=llm_client,
        )
    except Exception as exc:
        # Puedes loggear aquí si quieres
        raise HTTPException(status_code=500, detail=str(exc))

    return result
