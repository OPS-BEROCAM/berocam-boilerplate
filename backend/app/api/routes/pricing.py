# app/api/endpoints/pricing.py
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Path
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_empresa_actual
from app.pricing_ast_v2.service_pricing_compiler import (
    rebuild_pricing_for_servicio,
    rebuild_pricing_servicio_ii,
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
    Recompila las reglas de pricing de un servicio usando el AST unificado:

    - Genera/actualiza Servicio.ast_pricing_rules (fórmulas por opción).
    - Genera/actualiza Servicio.pricing_params (+version).

    Devuelve un resumen con:
    - moneda de la fórmula,
    - versión de pricing_params,
    - inconsistencias detectadas (si las hay),
    - estado general.
    """
    return rebuild_pricing_servicio_ii(
        db=db,
        empresa_id=str(empresa.id),
        servicio_id=str(servicio_id),
        llm_client=llm_client,
    )


@router.post("/{servicio_id}/rebuild_pricing_v2")
def rebuild_pricing_endpoint_v2(
    servicio_id: UUID = Path(..., description="ID del servicio (svc_id)"),
    db: Session = Depends(get_db),
    empresa=Depends(get_empresa_actual),
    llm_client: PricingLLMClient = Depends(get_pricing_llm_client),
):
    """
    Recompila pricing en un único AST a nivel de servicio, guardándolo en
    Servicio.ast_pricing_rules y actualizando pricing_params.
    """
    return rebuild_pricing_servicio_ii(
        db=db,
        empresa_id=str(empresa.id),
        servicio_id=str(servicio_id),
        llm_client=llm_client,
    )
