from __future__ import annotations

from pydantic import BaseModel
from sqlalchemy.orm import Session

from .models_pricing import PricingParams


class PricingParamsResponse(BaseModel):
    servicio_id: str
    variables: list
    param_specs: list


def get_pricing_params_tool(
    empresa_id: str,
    servicio_id: str,
    db: Session,
) -> PricingParamsResponse:
    """Tool de solo lectura: devuelve parámetros de tarificación de un servicio.

    El LLM la usa para saber qué variables debe rellenar antes de llamar a crear_cotizacion_tool.
    """
    from app.models.servicio import Servicio  # type: ignore

    servicio = (
        db.query(Servicio)
        .filter(Servicio.id == servicio_id, Servicio.empresa_id == empresa_id)
        .one()
    )

    if not servicio.pricing_params:
        raise ValueError("El servicio no tiene 'pricing_params' configurado.")

    pricing_params = PricingParams.model_validate(servicio.pricing_params)

    return PricingParamsResponse(
        servicio_id=str(servicio.id),
        variables=[v.dict() for v in pricing_params.variables],
        param_specs=[p.dict() for p in pricing_params.param_specs],
    )
