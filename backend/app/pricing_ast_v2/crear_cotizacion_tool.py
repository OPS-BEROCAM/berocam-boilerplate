from __future__ import annotations

from dataclasses import dataclass
import json
from typing import Any, Dict, List, Optional, Tuple, Union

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


# ─────────────────────────────────────────────────────────────
# Cache placeholder
# ─────────────────────────────────────────────────────────────

@dataclass
class PricingRuleCache:
    """
    Caché simple utilizada como placeholder para compatibilidad futura.
    Actualmente no implementa lógica de reutilización.
    """
    store: Dict[str, Any]

    def __init__(self) -> None:
        self.store = {}


# ─────────────────────────────────────────────────────────────
# Input / Output models
# ─────────────────────────────────────────────────────────────

class CrearCotizacionLineaInput(BaseModel):
    """
    Representa una línea de cotización.
    La opción de servicio no se recibe como entrada.
    La selección se realiza de forma determinista evaluando los predicados
    'applies_when' de todas las opciones disponibles para el servicio.
    """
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
    opcion_servicio_id: str
    cantidad: int
    total: Number
    mensaje: Optional[str] = None
    explicacion: Optional[str] = None


class CotizacionOut(BaseModel):
    currency: str
    total: Number
    lineas: List[CotizacionLineaOut]
    mensaje_resumen: Optional[str] = None


class CrearCotizacionResponse(BaseModel):
    status: str = "ok"
    empresa_id: str
    servicio_id: str
    cotizacion: CotizacionOut
    message_to_user: Optional[str] = None
    flags: List[str] = Field(default_factory=list)


# ─────────────────────────────────────────────────────────────
# Load service pricing configuration
# ─────────────────────────────────────────────────────────────

def _load_service_pricing(
    db: Session, empresa_id: str, servicio_id: str
) -> tuple[Servicio, PricingParams, PostPricingParams, Optional[PostPricingFormula]]:
    """
    Carga la configuración de pricing del servicio, incluyendo parámetros base
    y reglas de post-procesado (si existen).
    """
    servicio = (
        db.query(Servicio)
        .filter(Servicio.id == servicio_id, Servicio.empresa_id == empresa_id)
        .one()
    )

    if not servicio.pricing_params:
        raise ValueError("El servicio no tiene 'pricing_params' configurado.")

    pricing_params = PricingParams.parse_obj(servicio.pricing_params)
    post_params = PostPricingParams.parse_obj(servicio.post_pricing_params or {})

    post_formula: Optional[PostPricingFormula] = None
    if servicio.post_pricing_formula:
        post_formula = PostPricingFormula.parse_obj(servicio.post_pricing_formula)

    return servicio, pricing_params, post_params, post_formula


# ─────────────────────────────────────────────────────────────
# Formula evaluation helpers
# ─────────────────────────────────────────────────────────────

def _eval_formula(
    formula: ServicePricingFormula,
    variables: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Evalúa una fórmula de pricing base utilizando el motor AST.
    """
    ctx = EvalContext(
        variables=dict(variables or {}),
        constants=dict(formula.constants or {}),
    )
    result = eval_node(formula.formula, ctx)
    if isinstance(result, dict):
        return result
    if isinstance(result, (int, float)):
        return {"total": result}

    raise ValueError("La fórmula de pricing no devolvió un dict.")


def _apply_post_formula(
    post_formula: Optional[PostPricingFormula],
    base_result: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Aplica la post_pricing_formula del servicio al resultado base.
    """
    if not post_formula:
        return base_result

    vars_post = dict(base_result)
    vars_post["base_total"] = base_result.get("total")

    ctx = EvalContext(
        variables=vars_post,
        constants=dict(post_formula.constants or {}),
    )
    result = eval_node(post_formula.formula, ctx)

    if not isinstance(result, dict):
        if isinstance(result, (int, float)):
            result = {"total": result}
        else:
            # Si no es dict ni número, mantener el base_result
            return base_result

    # Mezclar resultado post con el base para no perder totales si faltan campos
    merged = dict(base_result)
    merged.update(result)
    return merged


# ─────────────────────────────────────────────────────────────
# Deterministic option selection (sin heurísticas)
# ─────────────────────────────────────────────────────────────

class PricingSelectionError(Exception):
    """Error base en la selección de opciones de pricing."""


class PricingNoMatchError(PricingSelectionError):
    """Ninguna opción cumple los predicados para las variables dadas."""


class PricingAmbiguousError(PricingSelectionError):
    """Más de una opción cumple los predicados para las variables dadas."""


def _as_number(x: Any) -> Optional[float]:
    if x is None:
        return None
    if isinstance(x, (int, float)):
        return float(x)
    try:
        return float(str(x).strip())
    except Exception:
        return None


def _match_value_against_cond(value: Any, cond: Dict[str, Any]) -> Tuple[bool, str]:
    """
    Evalúa un valor contra una condición declarativa simple.
    """
    if "eq" in cond:
        target = cond.get("eq")
        return value == target, f"eq({value},{target})"

    if "in" in cond:
        values = cond.get("in")
        if not isinstance(values, list):
            return False, "in_not_list"
        return value in values, f"in({value},{values})"

    v = _as_number(value)
    if v is None:
        return False, "value_not_numeric"

    mn = _as_number(cond.get("min")) if "min" in cond else None
    mx = _as_number(cond.get("max")) if "max" in cond else None

    if mn is not None and v < mn:
        return False, f"{v}<min({mn})"
    if mx is not None and v > mx:
        return False, f"{v}>max({mx})"

    return True, f"range_ok({mn},{mx})"


def eval_applies_when(
    applies_when: Dict[str, Any],
    variables: Dict[str, Any],
) -> Tuple[bool, List[str]]:
    """
    Evalúa todos los predicados de applies_when contra las variables de entrada.
    La decisión es estrictamente booleana.
    """
    if not applies_when:
        return True, ["no_predicates"]

    reasons: List[str] = []

    for var_name, cond in applies_when.items():
        if var_name not in variables:
            return False, [f"missing_var:{var_name}"]

        ok, reason = _match_value_against_cond(variables[var_name], cond)
        if not ok:
            return False, [f"{var_name}:{reason}"]

        reasons.append(f"{var_name}:{reason}")

    return True, reasons


def _get_applies_when(
    opcion: OpcionServicio,
    pf_ast: PricingFormulaAST,
) -> Dict[str, Any]:
    """
    Obtiene el bloque applies_when asociado a la opción.
    """
    raw = getattr(opcion, "applies_when", None)
    if isinstance(raw, dict):
        return raw

    # Prefer the AST-level applies_when if present.
    if isinstance(pf_ast.applies_when, dict) and pf_ast.applies_when:
        return pf_ast.applies_when

    meta = pf_ast.metadata or {}
    if isinstance(meta, dict) and isinstance(meta.get("applies_when"), dict):
        return meta["applies_when"]

    return {}


def select_unique_option(
    opciones: List[Tuple[OpcionServicio, PricingFormulaAST]],
    variables: Dict[str, Any],
) -> Tuple[OpcionServicio, PricingFormulaAST]:
    """
    Selecciona exactamente una opción aplicable.
    """
    matches: List[Tuple[OpcionServicio, PricingFormulaAST, List[str]]] = []

    for op, pf_ast in opciones:
        applies_when = _get_applies_when(op, pf_ast)
        matched, reasons = eval_applies_when(applies_when, variables)
        if matched:
            matches.append((op, pf_ast, reasons))

    if not matches:
        raise PricingNoMatchError("Ninguna opción coincide con las variables.")

    if len(matches) > 1:
        ids = [str(m[0].id) for m in matches]
        raise PricingAmbiguousError(f"Ambigüedad: múltiples opciones coinciden: {ids}")

    op, pf_ast, _ = matches[0]
    return op, pf_ast


# ─────────────────────────────────────────────────────────────
# Deterministic explanation helpers
# ─────────────────────────────────────────────────────────────

def _format_variables(variables: Dict[str, Any]) -> str:
    """
    Genera una representación estable y ordenada de las variables de entrada.
    """
    if not variables:
        return "-"
    return ", ".join(f"{k}={variables[k]!r}" for k in sorted(variables))


def _build_explicacion(
    *,
    opcion: OpcionServicio,
    variables: Dict[str, Any],
    quantity: int,
    currency: str,
    constants: Dict[str, Any],
    base_result: Dict[str, Any],
    final_total: Number,
) -> str:
    """
    Construye una explicación determinista de la operación realizada.
    """
    lines: List[str] = []

    lines.append(f"Opción seleccionada: {opcion.id}.")
    if opcion.descripcion:
        lines.append(f"Descripción: {opcion.descripcion}.")
    # Desglose principal (m2 y baños) si tenemos datos
    sup = _as_number(variables.get("superficie_m2") or variables.get("superficie_total"))
    price_m2 = _as_number(constants.get("precio_m2"))
    banos_tot = _as_number(variables.get("banos_total"))
    banos_incl = _as_number(constants.get("banos_incluidos"))
    recargo_bano = _as_number(constants.get("recargo_bano"))

    if sup is not None and price_m2 is not None:
        area_cost = sup * price_m2
        lines.append(f"{sup:g} m2 x {price_m2:g} {currency}/m2 = {area_cost:g} {currency}.")
    else:
        lines.append(f"Variables aplicadas: {_format_variables(variables)}.")

    if banos_tot is not None and banos_incl is not None and recargo_bano is not None:
        exceso = max(banos_tot - banos_incl, 0)
        recargo = exceso * recargo_bano
        lines.append(
            f"Recargo baños: max({banos_tot:g}-{banos_incl:g},0) x {recargo_bano:g} = {recargo:g} {currency}."
        )

    base_total = base_result.get("total")
    if isinstance(base_total, (int, float)):
        lines.append(f"Total base calculado: {base_total} {currency}.")

    lines.append(f"Cantidad: {quantity}.")
    lines.append(f"Total final: {final_total} {currency}.")

    base_total = base_result.get("total")
    if isinstance(base_total, (int, float)) and base_total != final_total:
        lines.append(
            f"El total base ({base_total} {currency}) fue ajustado por reglas posteriores."
        )

    # Añadir descripción del AST (cruda) para que el LLM pueda reformularla
    try:
        ast_desc = json.dumps(
            {"formula": opcion.pricing_formula_ast or {}, "constants": constants, "variables": variables},
            ensure_ascii=False,
            sort_keys=True,
        )
        lines.append(f"AST operación: {ast_desc}.")
    except Exception:
        pass

    return " ".join(lines)


# ─────────────────────────────────────────────────────────────
# Main tool
# ─────────────────────────────────────────────────────────────

def crear_cotizacion_tool(
    payload: CrearCotizacionRequest,
    db: Session,
    cache: Optional[PricingRuleCache] = None,
) -> CrearCotizacionResponse:
    """
    Genera una cotización completa a partir de un servicio y un conjunto de líneas.
    La decisión de opción y el cálculo del precio son estrictamente deterministas.
    """
    empresa_id = payload.empresa_id
    servicio_id = payload.servicio_id

    servicio, pricing_params, post_params, post_formula = _load_service_pricing(
        db, empresa_id, servicio_id
    )
    _ = (pricing_params, post_params, cache)

    opciones_db = (
        db.query(OpcionServicio)
        .filter(OpcionServicio.servicio_id == servicio_id)
        .all()
    )
    if not opciones_db:
        raise ValueError("El servicio no tiene opciones configuradas.")

    opciones_with_ast: List[Tuple[OpcionServicio, PricingFormulaAST]] = []
    for op in opciones_db:
        if not op.pricing_formula_ast:
            raise ValueError(f"Opción {op.id} sin pricing_formula_ast.")
        pf_ast = PricingFormulaAST.parse_obj(op.pricing_formula_ast)
        opciones_with_ast.append((op, pf_ast))

    currency: Optional[str] = None
    total: Number = 0
    lineas_out: List[CotizacionLineaOut] = []

    for linea in payload.lineas:
        opcion, pf_ast = select_unique_option(opciones_with_ast, linea.variables)

        base_formula = ServicePricingFormula(
            currency=pf_ast.currency,
            constants=pf_ast.constants,
            formula=pf_ast.formula,
            metadata=pf_ast.metadata,
        )
        currency = base_formula.currency or currency

        base_result = _eval_formula(base_formula, linea.variables)
        result_post = _apply_post_formula(post_formula, base_result)

        unit_price = result_post.get("unit_price") or result_post.get("total") or 0
        total_line = result_post.get("total") or unit_price

        if isinstance(total_line, (int, float)):
            total_line *= linea.quantity

        explicacion = result_post.get("explicacion") or _build_explicacion(
            opcion=opcion,
            variables=linea.variables,
            quantity=linea.quantity,
            currency=currency or payload.currency,
            constants=base_formula.constants,
            base_result=base_result,
            final_total=total_line,
        )

        lineas_out.append(
            CotizacionLineaOut(
                servicio_id=servicio_id,
                opcion_servicio_id=str(opcion.id),
                cantidad=linea.quantity,
                total=total_line,
                mensaje=opcion.descripcion,
                explicacion=explicacion,
            )
        )

        total += total_line if isinstance(total_line, (int, float)) else 0

    currency = currency or payload.currency or "EUR"

    if len(lineas_out) == 1:
        mensaje_resumen = lineas_out[0].explicacion
    else:
        mensaje_resumen = (
            f"Cotización con {len(lineas_out)} líneas. "
            f"Total: {total} {currency}."
        )

    cot_out = CotizacionOut(
        currency=currency,
        total=total,
        lineas=lineas_out,
        mensaje_resumen=mensaje_resumen,
    )

    return CrearCotizacionResponse(
        empresa_id=empresa_id,
        servicio_id=servicio_id,
        cotizacion=cot_out,
        message_to_user=mensaje_resumen,
        flags=[],
    )
