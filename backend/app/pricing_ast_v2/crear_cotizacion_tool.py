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
from .eval_node import EvalContext, eval_node, PricingEvalError, _resolve_name, _as_date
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
    servicios_solicitados: List[CrearCotizacionLineaInput]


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
    servicios_solicitados: List[CotizacionLineaOut]
    mensaje_resumen: Optional[str] = None


class CrearCotizacionResponse(BaseModel):
    status: str = "confirm"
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


def _describe_node(node: Any, ctx: EvalContext) -> Tuple[Any, str]:
    """
    Renderiza de forma determinista el AST y su valor, sin asumir nombres concretos.
    Devuelve (valor, descripción).
    """
    if isinstance(node, (int, float, bool)):
        return node, repr(node)

    if isinstance(node, str):
        val = _resolve_name(node, ctx)
        return val, f"{node}={val!r}"

    if isinstance(node, dict) and "var" in node and len(node) == 1:
        name = node["var"]
        val = _resolve_name(name, ctx)
        return val, f"{name}={val!r}"

    if not isinstance(node, dict) or len(node) != 1:
        raise PricingEvalError(f"Nodo de AST no soportado: {node!r}")

    op, value = next(iter(node.items()))

    def join(parts: List[str], sep: str) -> str:
        if len(parts) == 1:
            return parts[0]
        return f"({f' {sep} '.join(parts)})"

    if op == "sum":
        vals, descs = zip(*[_describe_node(v, ctx) for v in value])
        return sum(vals), join(list(descs), "+")

    if op == "mul":
        vals, descs = zip(*[_describe_node(v, ctx) for v in value])
        result: Number = 1
        for v in vals:
            result *= v
        return result, join(list(descs), "*")

    if op == "sub":
        a_val, a_desc = _describe_node(value[0], ctx)
        b_val, b_desc = _describe_node(value[1], ctx)
        return a_val - b_val, f"({a_desc} - {b_desc})"

    if op == "div":
        a_val, a_desc = _describe_node(value[0], ctx)
        b_val, b_desc = _describe_node(value[1], ctx)
        return a_val / b_val, f"({a_desc} / {b_desc})"

    if op == "if":
        cond_val, cond_desc = _describe_node(value[0], ctx)
        then_val, then_desc = _describe_node(value[1], ctx)
        else_val, else_desc = _describe_node(value[2], ctx)
        chosen_val, _ = (then_val, then_desc) if cond_val else (else_val, else_desc)
        return chosen_val, f"if {cond_desc} then {then_desc} else {else_desc}"

    if op == "max":
        vals_desc = [_describe_node(v, ctx) for v in value]
        vals = [vd[0] for vd in vals_desc]
        descs = [vd[1] for vd in vals_desc]
        return max(vals), f"max({', '.join(descs)})"

    if op == "min":
        vals_desc = [_describe_node(v, ctx) for v in value]
        vals = [vd[0] for vd in vals_desc]
        descs = [vd[1] for vd in vals_desc]
        return min(vals), f"min({', '.join(descs)})"

    if op == "round":
        val, d_val = _describe_node(value[0], ctx)
        dec, d_dec = _describe_node(value[1], ctx)
        return round(val, int(dec)), f"round({d_val}, {d_dec})"

    if op == "percent":
        base_val, base_desc = _describe_node(value[0], ctx)
        pct_val, pct_desc = _describe_node(value[1], ctx)
        return base_val * pct_val, f"{base_desc} * {pct_desc}"

    if op in ("gt", "gte", "lt", "lte", "eq"):
        a_val, a_desc = _describe_node(value[0], ctx)
        b_val, b_desc = _describe_node(value[1], ctx)
        cmp_map = {
            "gt": ">",
            "gte": ">=",
            "lt": "<",
            "lte": "<=",
            "eq": "==",
        }
        return eval_node({op: value}, ctx), f"({a_desc} {cmp_map[op]} {b_desc})"

    if op == "and":
        vals_desc = [_describe_node(v, ctx) for v in value]
        return all(vd[0] for vd in vals_desc), join([vd[1] for vd in vals_desc], "AND")

    if op == "or":
        vals_desc = [_describe_node(v, ctx) for v in value]
        return any(vd[0] for vd in vals_desc), join([vd[1] for vd in vals_desc], "OR")

    if op == "not":
        v_val, v_desc = _describe_node(value, ctx)
        return (not v_val), f"NOT({v_desc})"

    if op == "year":
        v_val, v_desc = _describe_node(value, ctx)
        return _as_date(v_val).year, f"year({v_desc})"

    if op == "month":
        v_val, v_desc = _describe_node(value, ctx)
        return _as_date(v_val).month, f"month({v_desc})"

    if op == "day":
        v_val, v_desc = _describe_node(value, ctx)
        return _as_date(v_val).day, f"day({v_desc})"

    if op == "date_between":
        target_val, target_desc = _describe_node(value[0], ctx)
        start_val, start_desc = _describe_node(value[1], ctx)
        end_val, end_desc = _describe_node(value[2], ctx)
        res = _as_date(target_val) >= _as_date(start_val) and _as_date(target_val) <= _as_date(end_val)
        return res, f"{target_desc} between {start_desc} and {end_desc}"

    raise PricingEvalError(f"Operador de AST no soportado: {op!r}")


def _describe_formula(formula: Any, variables: Dict[str, Any], constants: Dict[str, Any], currency: str) -> Optional[str]:
    """
    Devuelve una cadena que describe la operación del AST con valores sustituidos.
    """
    try:
        val, desc = _describe_node(
            formula,
            EvalContext(variables=dict(variables or {}), constants=dict(constants or {})),
        )
        return f"{desc} = {val} {currency}"
    except Exception:
        return None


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
    servicio_nombre: str,
    servicio_descripcion: Optional[str],
    pricing_params: PricingParams,
    pf_ast: PricingFormulaAST,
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

    if servicio_nombre:
        lines.append(f"Servicio: {servicio_nombre}.")

    opcion_label = (
        pf_ast.metadata.option_name
        if pf_ast.metadata and pf_ast.metadata.option_name
        else opcion.descripcion
        or str(opcion.id)
    )
    lines.append(f"Opción: {opcion_label}.")
    if pf_ast.metadata and pf_ast.metadata.source_text:
        lines.append(f"Fuente: {pf_ast.metadata.source_text}.")

    # Condiciones de applies_when (genérico)
    if pf_ast.applies_when:
        conds: List[str] = []
        for var, cond in sorted(pf_ast.applies_when.items()):
            parts = []
            if isinstance(cond, dict):
                if "eq" in cond:
                    parts.append(f"= {cond['eq']}")
                if "in" in cond:
                    parts.append(f"in {cond['in']}")
                if "min" in cond:
                    parts.append(f">= {cond['min']}")
                if "max" in cond:
                    parts.append(f"<= {cond['max']}")
            cond_text = " ".join(parts) if parts else str(cond)
            conds.append(f"{var} {cond_text}".strip())
        if conds:
            lines.append(f"Se aplica cuando: {'; '.join(conds)}.")

    # Variables usadas con descripciones del catálogo
    var_desc = {ps.name: (ps.description or ps.name) for ps in pricing_params.param_specs or []}
    vars_render = []
    for name in sorted(variables.keys()):
        label = var_desc.get(name, name)
        vars_render.append(f"{label}: {variables[name]!r}")
    if vars_render:
        lines.append(f"Parámetros de precio: {', '.join(vars_render)}.")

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
    rendered = _describe_formula(pf_ast.formula, variables, pf_ast.constants or {}, currency)
    if rendered:
        lines.append(f"Cálculo AST: {rendered}.")
    else:
        try:
            ast_desc = json.dumps(
                {"formula": opcion.pricing_formula_ast or {}, "constants": constants, "variables": variables},
                ensure_ascii=False,
                sort_keys=True,
            )
            lines.append(f"Cálculo AST (raw): {ast_desc}.")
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

    for linea in payload.servicios_solicitados: 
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
            servicio_nombre=servicio.nombre,
            servicio_descripcion=servicio.descripcion,
            pricing_params=pricing_params,
            pf_ast=pf_ast,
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
        servicios_solicitados=lineas_out,
        mensaje_resumen=mensaje_resumen,
    )

    return CrearCotizacionResponse(
        empresa_id=empresa_id,
        servicio_id=servicio_id,
        cotizacion=cot_out,
        message_to_user=mensaje_resumen,
        flags=[],
    )
