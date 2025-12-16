from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Union
from uuid import uuid4

from pydantic import BaseModel, Field, validator
from sqlalchemy.orm import Session

from .models_pricing import (
    PricingFormulaAST,
    PricingParams,
    PostPricingFormula,
    PostPricingParams,
    ServicePricingFormula,
)
from .eval_node import EvalContext, eval_node, PricingEvalError
from app.models.servicio import Servicio
from app.models.opcion_servicio import OpcionServicio

Number = Union[int, float]


@dataclass
class PricingRuleCache:
    """Caché simple (placeholder para compatibilidad)."""

    store: Dict[str, Any]

    def __init__(self) -> None:
        self.store = {}


class CrearCotizacionLineaInput(BaseModel):
    opcion_servicio_id: Optional[str] = None
    quantity: int = 1
    variables: Dict[str, Any] = Field(default_factory=dict)

    @validator("quantity")
    def _quantity_positive(cls, v):
        if v <= 0:
            raise ValueError("quantity debe ser > 0")
        return v


class CrearCotizacionRequest(BaseModel):
    empresa_id: str
    servicio_id: str
    currency: str = "EUR"
    cliente_id: str
    direccion_id: Optional[str] = None
    canal: Optional[str] = None
    observaciones: Optional[str] = None
    lineas: List[CrearCotizacionLineaInput]


class CotizacionLineaOut(BaseModel):
    servicio_id: str
    opcion_servicio_id: Optional[str]
    cantidad: int
    total: Number
    mensaje: Optional[str] = None
    explicacion: Optional[str] = None


class CotizacionOut(BaseModel):
    currency: str
    total: Number
    lineas: List[CotizacionLineaOut]
    mensaje_resumen: Optional[str] = None
    inconsistencias: Optional[List[Dict[str, Any]]] = None


class CrearCotizacionResponse(BaseModel):
    status: str = "ok"
    empresa_id: str
    servicio_id: str
    cotizacion: CotizacionOut
    flags: List[str] = Field(default_factory=list)


def _load_service_pricing(
    db: Session, empresa_id: str, servicio_id: str
) -> tuple[Servicio, PricingParams, PostPricingParams, PostPricingFormula]:
    servicio = (
        db.query(Servicio)
        .filter(Servicio.id == servicio_id, Servicio.empresa_id == empresa_id)
        .one()
    )
    if not servicio.pricing_params:
        raise ValueError("El servicio no tiene 'pricing_params' configurado.")

    pricing_params = PricingParams.parse_obj(servicio.pricing_params)
    post_params = PostPricingParams.parse_obj(servicio.post_pricing_params or {})

    raw_post_pf = servicio.post_pricing_formula or {
        "currency": pricing_params.currency,
        "constants": {},
        "formula": {"sum": [0, 0]},
        "metadata": {"description": "sin ajustes"},
    }
    post_formula = PostPricingFormula.parse_obj(raw_post_pf)

    return servicio, pricing_params, post_params, post_formula


def _eval_formula(
    formula: ServicePricingFormula,
    variables: Dict[str, Any],
) -> Dict[str, Any]:
    ctx = EvalContext(variables=dict(variables or {}), constants=dict(formula.constants or {}))
    result = eval_node(formula.formula, ctx)
    if not isinstance(result, dict):
        raise ValueError("La fórmula de pricing no devolvió un dict.")
    return result


def _apply_post_formula(
    post_formula: Optional[PostPricingFormula],
    base_result: Dict[str, Any],
) -> Dict[str, Any]:
    if not post_formula:
        return base_result
    vars_post = dict(base_result)
    vars_post["base_total"] = base_result.get("total")
    ctx = EvalContext(variables=vars_post, constants=dict(post_formula.constants or {}))
    result = eval_node(post_formula.formula, ctx)
    if not isinstance(result, dict):
        raise ValueError("La post_pricing_formula no devolvió un dict.")
    return result


def crear_cotizacion_tool(
    payload: CrearCotizacionRequest,
    db: Session,
    cache: Optional[PricingRuleCache] = None,
) -> CrearCotizacionResponse:
    empresa_id = payload.empresa_id
    servicio_id = payload.servicio_id

    servicio, pricing_params, post_params, post_formula = _load_service_pricing(
        db, empresa_id, servicio_id
    )
    _ = (pricing_params, post_params)  # usadas para validación/carga; no se necesitan aquí
    currency: Optional[str] = None

    total: Number = 0
    lineas_out: List[CotizacionLineaOut] = []
    global_flags: List[str] = []

    for linea in payload.lineas:
        opcion = (
            db.query(OpcionServicio)
            .filter(OpcionServicio.id == linea.opcion_servicio_id)
            .one_or_none()
        )
        if not opcion:
            raise ValueError(f"Opción {linea.opcion_servicio_id} no existe.")
        if not opcion.pricing_formula_ast:
            raise ValueError(f"Opción {opcion.id} no tiene pricing_formula_ast.")

        pf_ast = PricingFormulaAST.parse_obj(opcion.pricing_formula_ast)
        base_formula = ServicePricingFormula(
            currency=pf_ast.currency,
            constants=pf_ast.constants,
            formula=pf_ast.formula,
            metadata=pf_ast.metadata,
        )
        currency = base_formula.currency

        try:
            base_result = _eval_formula(base_formula, linea.variables)
        except PricingEvalError as exc:  # noqa: BLE001
            raise ValueError(f"Error evaluando fórmula base: {exc}") from exc
        result_post = _apply_post_formula(post_formula, base_result)

        opcion_id = result_post.get("opcion_servicio_id") or linea.opcion_servicio_id
        unit_price = result_post.get("unit_price") or result_post.get("total") or 0
        total_line = result_post.get("total") or unit_price
        if isinstance(total_line, (int, float)) and linea.quantity:
            total_line = total_line * linea.quantity

        desc_opcion = None
        if opcion_id == str(opcion.id):
            desc_opcion = opcion.descripcion

        lineas_out.append(
            CotizacionLineaOut(
                servicio_id=servicio_id,
                opcion_servicio_id=opcion_id,
                cantidad=linea.quantity,
                total=total_line,
                mensaje=desc_opcion,
                explicacion=result_post.get("explicacion"),
            )
        )
        total += total_line if isinstance(total_line, (int, float)) else 0

    currency = currency or "EUR"

    if len(lineas_out) == 1:
        l0 = lineas_out[0]
        base_msg = f"El servicio tiene un precio total de {l0.total} {currency}."
        mensaje_resumen = f"{l0.mensaje}. {base_msg}" if l0.mensaje else base_msg
    else:
        mensaje_resumen = f"Cotización para {len(lineas_out)} líneas de servicio, total {total} {currency}."

    inconsistencias_raw = getattr(servicio, "pricing_inconsistencias", None)
    if isinstance(inconsistencias_raw, dict):
        inconsistencias_out = inconsistencias_raw.get("items") or []
    else:
        inconsistencias_out = inconsistencias_raw or []

    cot_out = CotizacionOut(
        currency=currency,
        total=total,
        lineas=lineas_out,
        mensaje_resumen=mensaje_resumen,
        inconsistencias=inconsistencias_out,
    )

    return CrearCotizacionResponse(
        empresa_id=empresa_id,
        servicio_id=servicio_id,
        cotizacion=cot_out,
        flags=global_flags,
    )
