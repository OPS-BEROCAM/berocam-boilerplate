from __future__ import annotations

from dataclasses import dataclass
import json
import logging
import re
from typing import Any, Dict, List, Optional, Tuple, Union

from pydantic import BaseModel, Field, field_validator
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
from app.services.cache_service import CacheCentral


Number = Union[int, float]
logger = logging.getLogger(__name__)


def _normalize_lang_code(raw: Optional[str]) -> str:
    value = str(raw or "").strip().lower()
    if not value:
        return "es"
    return value.split("-", 1)[0].split("_", 1)[0] or "es"


def _format_number(value: Any) -> str:
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if value.is_integer():
            return str(int(value))
        return f"{value:.2f}"
    return str(value)


def _humanize_param_name(name: str) -> str:
    if not name:
        return ""
    return name.replace("_", " ").strip().capitalize()


def _enum_values_text_for_param(
    pricing_params: Optional[PricingParams],
    field_name: str,
) -> Optional[str]:
    if not pricing_params:
        return None
    for spec in (pricing_params.param_specs or []):
        if getattr(spec, "name", None) != field_name:
            continue
        values = getattr(spec, "values", None)
        if not isinstance(values, list) or not values:
            return None
        clean_values: List[str] = []
        for v in values:
            if isinstance(v, str):
                vv = v.strip()
                if vv:
                    clean_values.append(vv)
                continue
            if isinstance(v, (int, float)):
                clean_values.append(str(v))
        if clean_values:
            return ", ".join(clean_values)
        return None
    return None


def _range_text_for_param(
    pricing_params: Optional[PricingParams],
    field_name: str,
) -> Optional[str]:
    if not pricing_params:
        return None
    for spec in (pricing_params.param_specs or []):
        if getattr(spec, "name", None) != field_name:
            continue
        mn = getattr(spec, "min", None)
        mx = getattr(spec, "max", None)
        if mn is None and mx is None:
            return None
        if mn is not None and mx is not None:
            return f"{mn} - {mx}"
        if mn is not None:
            return f">= {mn}"
        return f"<= {mx}"
    return None


def _build_ask_item(
    servicio_id: str,
    field_name: str,
    instruction: str,
    pricing_params: Optional[PricingParams],
    extra_hint: Optional[str] = None,
    lang: str = "es",
) -> str:
    enum_values_text = _enum_values_text_for_param(pricing_params, field_name)
    if enum_values_text:
        if lang == "fr":
            instruction = f"{instruction}. Choisissez une option dans cette liste : {enum_values_text}"
        elif lang == "en":
            instruction = f"{instruction}. Choose an option from this list: {enum_values_text}"
        else:
            instruction = f"{instruction}. Elige una opción de esta lista: {enum_values_text}"
    else:
        range_text = _range_text_for_param(pricing_params, field_name)
        if range_text:
            if lang == "fr":
                instruction = f"{instruction}. Plage valide : {range_text}"
            elif lang == "en":
                instruction = f"{instruction}. Valid range: {range_text}"
            else:
                instruction = f"{instruction}. Rango válido: {range_text}"
    if extra_hint:
        instruction = f"{instruction}. {extra_hint}"
    return f"servicio={servicio_id} | campo={field_name} | instrucciones={instruction}"


def _extract_min_max(cond: Any) -> tuple[Optional[Number], Optional[Number]]:
    if not isinstance(cond, dict):
        return None, None
    mn = cond.get("min")
    mx = cond.get("max")
    return (
        mn if isinstance(mn, (int, float)) else None,
        mx if isinstance(mx, (int, float)) else None,
    )


def _build_quote_summary_message(
    *,
    lang: str,
    currency: str,
    total: Number,
    line_details: List[Dict[str, Any]],
) -> str:
    amount_txt = _format_number(total)

    if len(line_details) == 1:
        detail = line_details[0]
        variables = detail.get("variables") or {}
        superficie = variables.get("superficie_m2")
        total_line = detail.get("total")
        applies_when = detail.get("applies_when") or {}

        if isinstance(superficie, (int, float)) and isinstance(total_line, (int, float)) and superficie > 0:
            rate_txt = _format_number(total_line / superficie)
            mn, mx = _extract_min_max(applies_when.get("superficie_m2"))

            if lang == "fr":
                range_txt = (
                    f", applicable aux surfaces entre {_format_number(mn)} et {_format_number(mx)} metres carres"
                    if mn is not None and mx is not None
                    else ""
                )
                return (
                    f"Le service demande correspond a une surface de {_format_number(superficie)} metres carres. "
                    f"Le cout total de ce service est de {amount_txt} {currency}. "
                    f"Ce prix est base sur un tarif de {rate_txt} {currency} par metre carre{range_txt}."
                )
            if lang == "en":
                range_txt = (
                    f", applicable to surfaces between {_format_number(mn)} and {_format_number(mx)} square meters"
                    if mn is not None and mx is not None
                    else ""
                )
                return (
                    f"The requested service corresponds to an area of {_format_number(superficie)} square meters. "
                    f"The total cost of this service is {amount_txt} {currency}. "
                    f"This price is based on a rate of {rate_txt} {currency} per square meter{range_txt}."
                )
            range_txt = (
                f", aplicable para superficies entre {_format_number(mn)} y {_format_number(mx)} metros cuadrados"
                if mn is not None and mx is not None
                else ""
            )
            return (
                f"El servicio solicitado corresponde a una superficie de {_format_number(superficie)} metros cuadrados. "
                f"El costo total de este servicio es de {amount_txt} {currency}. "
                f"Este precio se basa en una tarifa de {rate_txt} {currency} por metro cuadrado{range_txt}."
            )

    if lang == "fr":
        return f"Le montant total du devis est de {amount_txt} {currency}."
    if lang == "en":
        return f"The total quote amount is {amount_txt} {currency}."
    return f"El importe total de la cotización es de {amount_txt} {currency}."


def _build_quote_confirmation_message(
    *,
    lang: str,
    currency: str,
    total: Number,
    line_details: List[Dict[str, Any]],
) -> str:
    summary = _build_quote_summary_message(
        lang=lang,
        currency=currency,
        total=total,
        line_details=line_details,
    )
    if lang == "fr":
        return f"{summary} Etes-vous d'accord avec ce devis ?"
    if lang == "en":
        return f"{summary} Do you agree with this quote?"
    return f"{summary} ¿Está de acuerdo con esta cotización?"


def _normalize_required_variables_case(
    variables: Dict[str, Any],
    required_vars: set[str],
) -> Dict[str, Any]:
    """
    Normaliza claves de variables requeridas ignorando mayúsculas/minúsculas.
    Ejemplo: si se requiere "btu" y llega "BTU", copia el valor a "btu".
    """
    out = dict(variables or {})
    if not out or not required_vars:
        return out

    def _equiv_key(name: str) -> str:
        raw = re.sub(r"[^a-z0-9]+", "", (name or "").casefold())
        # Equivalencias frecuentes para área en m2 (ej: mts2, metros_cuadrados, m2)
        if raw in {"mts2", "m2", "metrocuadrado", "metroscuadrados", "metros2"}:
            return "__area_m2__"
        return raw

    lower_index: Dict[str, List[str]] = {}
    equiv_index: Dict[str, List[str]] = {}
    for k in out.keys():
        if not isinstance(k, str) or not k:
            continue
        lower_index.setdefault(k.casefold(), []).append(k)
        eqk = _equiv_key(k)
        if eqk:
            equiv_index.setdefault(eqk, []).append(k)

    for req in required_vars:
        if not isinstance(req, str) or not req or req in out:
            continue
        matches = lower_index.get(req.casefold(), [])
        if len(matches) == 1:
            out[req] = out[matches[0]]
            continue
        eq_matches = equiv_index.get(_equiv_key(req), [])
        if len(eq_matches) == 1:
            out[req] = out[eq_matches[0]]

    return out


@dataclass
class ServicioLigero:
    id: str
    nombre: Optional[str]
    descripcion: Optional[str]


@dataclass
class OpcionLigera:
    id: str
    descripcion: Optional[str] = None
    activo: bool = True
    applies_when: Optional[Dict[str, Any]] = None


def _normalize_if_predicates(node: Any) -> Any:
    """
    Normaliza predicados en nodos 'if' cuando vienen como listas en lugar de dicts (ej. [{'var': 'x'}]).
    Evita fallos en eval_node por predicados no soportados.
    """
    if isinstance(node, dict):
        # Normaliza operadores lógicos que no vienen como lista
        if len(node) == 1:
            op, val = next(iter(node.items()))
            if op in ("and", "or"):
                val_list = val if isinstance(val, list) else [val]
                return {
                    op: [_normalize_if_predicates(v) for v in val_list],
                }
            # Aplana listas unitarias en otros operadores (year, month, eq, etc.)
            if isinstance(val, list) and len(val) == 1:
                val = val[0]
            return {op: _normalize_if_predicates(val)}
        if "if" in node and isinstance(node["if"], list) and len(node["if"]) == 3:
            cond, then, els = node["if"]
            if isinstance(cond, list):
                cond = {"and": cond}
            return {
                "if": [
                    _normalize_if_predicates(cond),
                    _normalize_if_predicates(then),
                    _normalize_if_predicates(els),
                ]
            }
        return {k: _normalize_if_predicates(v) for k, v in node.items()}
    if isinstance(node, list):
        # Mantener como lista; si se necesita envolver en AND se hará en el llamador
        return [_normalize_if_predicates(v) for v in node]
    return node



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
    servicio_id: str
    quantity: int = 1
    variables: Dict[str, Any] = Field(default_factory=dict)

    @field_validator("quantity")
    def _quantity_positive(cls, v):
        if v <= 0:
            raise ValueError("quantity debe ser > 0")
        return v


class CrearCotizacionRequest(BaseModel):
    empresa_id: str
    currency: str = "EUR"
    servicios_solicitados: List[CrearCotizacionLineaInput]
    lang: Optional[str] = None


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
    cotizacion: CotizacionOut
    message_to_user: Optional[str] = None
    message: Optional[str] = None  # Alias amigable para post_tools
    ask_spec: Optional[str] = None
    missing: List[str] = Field(default_factory=list)
    needs_human: bool = False
    help_request_summary: Optional[str] = None


# ─────────────────────────────────────────────────────────────
# Load service pricing configuration
# ─────────────────────────────────────────────────────────────

def _load_service_pricing(
    db: Session, empresa_id: str, servicio_id: str
) -> tuple[Servicio, PricingParams, PostPricingParams, Optional[Dict[str, Any]]]:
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

    pricing_params = PricingParams.model_validate(servicio.pricing_params)
    post_params = PostPricingParams.model_validate(servicio.post_pricing_params or {})

    post_rule: Optional[Dict[str, Any]] = None
    if isinstance(servicio.pricing_inconsistencias, dict):
        post_rule = servicio.pricing_inconsistencias.get("post_pricing_rule")
    if not post_rule and servicio.post_pricing_formula:
        # Backward compatibility: si aún existe post_pricing_formula previa, se expone como regla bruta.
        post_rule = servicio.post_pricing_formula

    return servicio, pricing_params, post_params, post_rule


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


def _apply_post_rule(
    post_rule: Optional[Dict[str, Any]],
    base_result: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Aplica la regla post_pricing (pred + rule) al resultado base.
    Primero evalúa si aplica (predicado) y luego ejecuta el ajuste.
    """
    if not post_rule or not isinstance(post_rule, dict):
        logger.info("[post_rule] skip: no rule")
        return base_result

    # La regla puede venir como bloque completo {"post_pricing_rule": {...}}
    pr = post_rule.get("post_pricing_rule") if "post_pricing_rule" in post_rule else post_rule
    if not isinstance(pr, dict):
        logger.info("[post_rule] skip: pr is not dict (%s)", type(pr))
        return base_result

    rule = pr.get("rule") if isinstance(pr.get("rule"), dict) else {}
    rtype = rule.get("type")
    direction = rule.get("direction")
    value = rule.get("value")

    base_total = base_result.get("total")
    if not isinstance(base_total, (int, float)):
        logger.info("[post_rule] skip: base_total not numeric (%s)", base_total)
        return base_result

    # Evalúa predicado si existe
    applies_when = pr.get("applies_when") if isinstance(pr.get("applies_when"), dict) else {}
    pred_raw = applies_when.get("pred") if isinstance(applies_when, dict) else None
    if pred_raw:
        if isinstance(pred_raw, list):
            pred_norm = {"and": _normalize_if_predicates(pred_raw)}
        else:
            pred_norm = _normalize_if_predicates(pred_raw)
        vars_post = dict(base_result)
        # Inyecta variables originales para predicado (ej. fecha_servicio)
        if "variables" in base_result and isinstance(base_result.get("variables"), dict):
            vars_post.update(base_result["variables"])
        vars_post["base_total"] = base_total
        ctx = EvalContext(variables=vars_post, constants={})
        try:
            cond = eval_node(pred_norm, ctx)
            if isinstance(cond, bool):
                if not cond:
                    logger.info("[post_rule] pred=false, no aplica (pred=%s vars=%s)", pred_norm, vars_post)
                    return base_result
            else:
                logger.info("[post_rule] pred no boolean (%s), se ignora", cond)
                return base_result
        except Exception as exc:
            logger.warning(
                "[post_rule] fallo evaluando predicado: %s pred_norm=%s pred_raw=%s vars=%s",
                exc,
                pred_norm,
                pred_raw,
                vars_post,
            )
            return base_result

    # Aplica la operación
    if rtype == "percentage" and isinstance(value, (int, float)):
        factor = 1 - (value / 100.0) if direction == "discount" else 1 + (value / 100.0)
        new_total: Number = base_total * factor
        logger.info("[post_rule] aplica percentage: base=%s value=%s dir=%s => total=%s", base_total, value, direction, new_total)
    elif rtype == "fixed" and isinstance(value, (int, float)):
        new_total = base_total - value if direction == "discount" else base_total + value
        logger.info("[post_rule] aplica fixed: base=%s value=%s dir=%s => total=%s", base_total, value, direction, new_total)
    else:
        # rule none o no soportada
        logger.info("[post_rule] skip: tipo no soportado (%s)", rtype)
        return base_result

    merged = dict(base_result)
    merged["total"] = new_total
    return merged


# ─────────────────────────────────────────────────────────────
# Post-pricing helpers
# ─────────────────────────────────────────────────────────────

def _describe_post_adjustment(post_rule: Optional[Dict[str, Any]], base_result: Dict[str, Any], result_post: Dict[str, Any]) -> Optional[str]:
    """
    Devuelve una descripción breve del ajuste post-pricing aplicado, si hay cambio de total.
    """
    if not isinstance(post_rule, dict):
        return None
    base_total = base_result.get("total")
    new_total = result_post.get("total")
    if not isinstance(base_total, (int, float)) or not isinstance(new_total, (int, float)):
        return None
    if abs(new_total - base_total) < 1e-6:
        return None

    pr = post_rule.get("post_pricing_rule") if "post_pricing_rule" in post_rule else post_rule
    rule = pr.get("rule") if isinstance(pr, dict) else {}
    rtype = rule.get("type")
    direction = rule.get("direction")
    value = rule.get("value")
    meta = pr.get("metadata") if isinstance(pr, dict) else {}
    source = meta.get("source_text") if isinstance(meta, dict) else None
    parts = []
    if rtype == "percentage" and isinstance(value, (int, float)):
        parts.append(f"{'descuento' if direction == 'discount' else 'recargo'} {value}%")
    elif rtype == "fixed" and isinstance(value, (int, float)):
        parts.append(f"{'descuento' if direction == 'discount' else 'recargo'} fijo de {value}")
    else:
        parts.append("ajuste post-pricing aplicado")
    parts.append(f"total {base_total} -> {new_total}")
    if source:
        parts.append(f"motivo: {source}")
    return ". ".join(parts)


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


def _format_constraint_value(value: Any) -> str:
    if isinstance(value, float):
        if value.is_integer():
            return str(int(value))
        return f"{value:g}"
    return str(value)


def _constraint_hint_from_applies_when(
    opciones: List[Tuple[OpcionServicio, PricingFormulaAST]],
    field_name: str,
) -> Optional[str]:
    discrete: set[str] = set()
    ranges: set[Tuple[Optional[float], Optional[float]]] = set()

    for op, pf_ast in opciones:
        applies_when = _get_applies_when(op, pf_ast)
        cond = applies_when.get(field_name)
        if not isinstance(cond, dict):
            continue

        if "eq" in cond:
            discrete.add(_format_constraint_value(cond.get("eq")))

        in_values = cond.get("in")
        if isinstance(in_values, list):
            for v in in_values:
                discrete.add(_format_constraint_value(v))

        mn = _as_number(cond.get("min")) if "min" in cond else None
        mx = _as_number(cond.get("max")) if "max" in cond else None
        if mn is not None or mx is not None:
            ranges.add((mn, mx))

    if not discrete and not ranges:
        return None

    chunks: List[str] = []
    if discrete:
        chunks.append(", ".join(sorted(discrete)))

    if ranges:
        def _sort_key(item: Tuple[Optional[float], Optional[float]]) -> Tuple[float, float]:
            mn, mx = item
            return (
                float("-inf") if mn is None else float(mn),
                float("inf") if mx is None else float(mx),
            )

        range_chunks: List[str] = []
        for mn, mx in sorted(ranges, key=_sort_key):
            if mn is not None and mx is not None:
                range_chunks.append(f"{_format_constraint_value(mn)} - {_format_constraint_value(mx)}")
            elif mn is not None:
                range_chunks.append(f">= {_format_constraint_value(mn)}")
            elif mx is not None:
                range_chunks.append(f"<= {_format_constraint_value(mx)}")
        if range_chunks:
            chunks.append(", ".join(range_chunks))

    if not chunks:
        return None
    return "Opciones/rangos válidos: " + " | ".join(chunks)


def _detect_over_max_for_manual_quote(
    opciones: List[Tuple[OpcionServicio, PricingFormulaAST]],
    variables: Dict[str, Any],
) -> Optional[str]:
    findings: List[str] = []

    for field_name, raw_value in sorted((variables or {}).items()):
        value_num = _as_number(raw_value)
        if value_num is None:
            continue

        max_candidates: List[float] = []
        for op, pf_ast in opciones:
            applies_when = _get_applies_when(op, pf_ast)
            cond = applies_when.get(field_name)
            if not isinstance(cond, dict):
                continue
            if "max" not in cond:
                continue
            max_value = _as_number(cond.get("max"))
            if max_value is not None:
                max_candidates.append(max_value)

        if not max_candidates:
            continue

        max_allowed = max(max_candidates)
        if value_num > max_allowed:
            findings.append(
                f"{field_name}={_format_constraint_value(value_num)} > max={_format_constraint_value(max_allowed)}"
            )

    if not findings:
        return None
    return "; ".join(findings)


def _is_empty_formula(formula: Any) -> bool:
    if formula is None:
        return True
    if isinstance(formula, dict) and not formula:
        return True
    return False


def _is_manual_quote_option(opcion: OpcionServicio, pf_ast: PricingFormulaAST) -> bool:
    def _has_marker(text: Optional[str]) -> bool:
        if not isinstance(text, str):
            return False
        t = text.casefold()
        return "a conversar" in t or "cotizacion manual" in t or "cotización manual" in t

    if _has_marker(getattr(opcion, "descripcion", None)):
        return True

    meta = pf_ast.metadata
    if meta:
        if _has_marker(getattr(meta, "source_text", None)):
            return True
        if _has_marker(getattr(meta, "description", None)):
            return True
        if _has_marker(getattr(meta, "option_name", None)):
            return True
    return False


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
    var_desc = {
        ps.name: (ps.description or _humanize_param_name(ps.name))
        for ps in pricing_params.param_specs or []
    }
    vars_render = []
    for name in sorted(variables.keys()):
        label = var_desc.get(name, _humanize_param_name(name))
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

    # Descripción resumida del cálculo con valores sustituidos (sin mencionar AST)
    rendered = _describe_formula(pf_ast.formula, variables, pf_ast.constants or {}, currency)
    if rendered:
        lines.append(f"Cálculo: {rendered}.")

    return " ".join(lines)


# ─────────────────────────────────────────────────────────────
# Service context cacheable loader
# ─────────────────────────────────────────────────────────────

def get_service_ctx(
    *,
    servicio_id: str,
    empresa_id: str,
    db: Session,
    local_cache: Optional[Dict[str, Dict[str, Any]]] = None,
    ttl: int = 31_536_000,  # 1 año
) -> Dict[str, Any]:
    """
    Carga el contexto de pricing de un servicio con caché híbrida (memoria + persistente).
    Si se pasa local_cache, también lo reutiliza dentro de la misma ejecución.
    """
    if local_cache is not None and servicio_id in local_cache:
        return local_cache[servicio_id]

    cache_key = f"pricing_ast_v2:svc_ctx:{empresa_id}:{servicio_id}"

    def _build_ctx_for_cache() -> Dict[str, Any]:
        servicio, pricing_params, post_params, post_rule = _load_service_pricing(
            db, empresa_id, servicio_id
        )

        required_vars = {
            v.name for v in (pricing_params.variables or []) if getattr(v, "required", False)
        }
        required_vars |= {
            ps.name for ps in (pricing_params.param_specs or []) if getattr(ps, "required", False)
        }

        opciones_db = (
            db.query(OpcionServicio)
            .filter(OpcionServicio.servicio_id == servicio_id)
            .all()
        )
        if not opciones_db:
            raise ValueError("El servicio no tiene opciones configuradas.")

        opciones_dump: List[Dict[str, Any]] = []
        for op in opciones_db:
            if not op.pricing_formula_ast:
                raise ValueError(f"Opción {op.id} sin pricing_formula_ast.")
            pf_ast = PricingFormulaAST.model_validate(op.pricing_formula_ast)
            opciones_dump.append(
                {
                    "id": str(op.id),
                    "descripcion": op.descripcion,
                    "activo": getattr(op, "activo", True),
                    "applies_when": getattr(op, "applies_when", None),
                    "pf_ast": pf_ast.model_dump(),
                }
            )

        return {
            "servicio": {
                "id": str(servicio.id),
                "nombre": servicio.nombre,
                "descripcion": servicio.descripcion,
            },
            "pricing_params": pricing_params.model_dump(),
            "post_pricing_params": post_params.model_dump(),
            "post_rule": post_rule,
            "opciones": opciones_dump,
            "required_vars": sorted(required_vars),
        }

    cached_ctx = CacheCentral.get_or_set(db, cache_key, _build_ctx_for_cache, ttl=ttl)

    servicio_data = cached_ctx["servicio"]
    pricing_params = PricingParams.model_validate(cached_ctx["pricing_params"])
    post_pricing_params = (
        PostPricingParams.model_validate(cached_ctx["post_pricing_params"])
        if cached_ctx.get("post_pricing_params")
        else PostPricingParams()
    )
    post_rule = cached_ctx.get("post_rule")

    opciones_with_ast: List[Tuple[OpcionLigera, PricingFormulaAST]] = []
    for op_dump in cached_ctx["opciones"]:
        pf_ast = PricingFormulaAST.model_validate(op_dump["pf_ast"])
        op = OpcionLigera(
            id=op_dump["id"],
            descripcion=op_dump.get("descripcion"),
            activo=op_dump.get("activo", True),
            applies_when=op_dump.get("applies_when"),
        )
        opciones_with_ast.append((op, pf_ast))

    ctx = {
        "servicio": ServicioLigero(
            id=servicio_data["id"],
            nombre=servicio_data.get("nombre"),
            descripcion=servicio_data.get("descripcion"),
        ),
        "pricing_params": pricing_params,
        "post_pricing_params": post_pricing_params,
        "post_pricing_rule": post_rule,
        "opciones": opciones_with_ast,
        "required_vars": set(cached_ctx.get("required_vars", [])),
    }

    if local_cache is not None:
        local_cache[servicio_id] = ctx

    return ctx


# ─────────────────────────────────────────────────────────────
# Main tool
# ─────────────────────────────────────────────────────────────

def crear_cotizacion_tool(
    payload: CrearCotizacionRequest,
    db: Session,
) -> CrearCotizacionResponse:
    """
    Genera una cotización completa a partir de uno o varios servicios (servicio_id por línea).
    La decisión de opción y el cálculo del precio son estrictamente deterministas.
    """
    empresa_id = payload.empresa_id
    lang = _normalize_lang_code(payload.lang)

    # Cache por servicio para evitar recargas repetidas en cotizaciones con varias líneas.
    service_ctx: Dict[str, Dict[str, Any]] = {}

    currency: Optional[str] = None
    total: Number = 0
    lineas_out: List[CotizacionLineaOut] = []
    line_details: List[Dict[str, Any]] = []
    missing_all: List[Tuple[str, List[str]]] = []

    for linea in payload.servicios_solicitados:
        ctx = get_service_ctx(
            servicio_id=linea.servicio_id,
            empresa_id=empresa_id,
            db=db,
            local_cache=service_ctx,
        )
        servicio = ctx["servicio"]
        pricing_params = ctx["pricing_params"]
        post_pricing_params: PostPricingParams = ctx.get("post_pricing_params") or PostPricingParams()
        post_rule = ctx["post_pricing_rule"]
        opciones_with_ast = ctx["opciones"]
        required_vars = set(ctx["required_vars"])
        # añadir variables requeridas de post_pricing_params
        required_vars |= {
            v.name for v in (post_pricing_params.variables or []) if getattr(v, "required", False)
        }
        line_variables = _normalize_required_variables_case(
            variables=dict(linea.variables or {}),
            required_vars=required_vars,
        )

        # Validar presencia de variables requeridas antes de elegir opción
        missing_vars = [
            name for name in sorted(required_vars)
            if name not in line_variables or line_variables.get(name) in (None, "")
        ]
        if missing_vars:
            missing_all.append((linea.servicio_id, missing_vars))
            continue

        try:
            opcion, pf_ast = select_unique_option(opciones_with_ast, line_variables)
        except PricingNoMatchError:
            currency = currency or payload.currency or "EUR"
            over_max_reason = _detect_over_max_for_manual_quote(opciones_with_ast, line_variables)
            if over_max_reason:
                if lang == "fr":
                    msg = (
                        "Il n'existe pas de tarif automatique pour les valeurs indiquees. "
                        "Je vais transmettre votre demande a une personne de l'equipe pour un devis manuel."
                    )
                elif lang == "en":
                    msg = (
                        "There is no automatic rate for the values provided. "
                        "I will forward your case to a team member for a manual quote."
                    )
                else:
                    msg = (
                        "Para los valores indicados no existe tarifa automática. "
                        "Voy a derivar tu caso a una persona del equipo para cotización manual."
                    )
                servicio_nombre = (servicio.nombre or "").strip() or "N/D"
                summary = (
                    "Cotización manual requerida por rango fuera de cobertura automática. "
                    f"Servicio={servicio_nombre} [id={linea.servicio_id}]. "
                    f"Detalle={over_max_reason}. "
                    f"Variables={_format_variables(line_variables)}."
                )
                cot_out = CotizacionOut(
                    currency=currency,
                    total=0,
                    servicios_solicitados=[],
                    mensaje_resumen=None,
                )
                return CrearCotizacionResponse(
                    status="error",
                    empresa_id=empresa_id,
                    cotizacion=cot_out,
                    message_to_user=msg,
                    message=msg,
                    ask_spec=None,
                    missing=[],
                    needs_human=True,
                    help_request_summary=summary,
                )
            param_specs = pricing_params.param_specs or []
            ask_fields = [ps.name for ps in param_specs if getattr(ps, "name", None)]
            applies_when_fields = sorted(
                {
                    var_name
                    for op, pf_ast in opciones_with_ast
                    for var_name in (_get_applies_when(op, pf_ast) or {}).keys()
                    if isinstance(var_name, str) and var_name
                }
            )
            if applies_when_fields:
                ask_fields = [name for name in ask_fields if name in applies_when_fields] or applies_when_fields
            if not ask_fields:
                ask_fields = sorted(set(line_variables.keys()) or required_vars)
            constraint_hints = {
                name: _constraint_hint_from_applies_when(opciones_with_ast, name)
                for name in ask_fields
            }
            ask_items = [
                    _build_ask_item(
                        servicio_id=linea.servicio_id,
                        field_name=name,
                        instruction=(
                            f"Indiquez une valeur valide pour {name}" if lang == "fr"
                            else f"Provide a valid value for {name}" if lang == "en"
                            else f"Indica un valor válido para {name}"
                        ),
                        pricing_params=pricing_params,
                        extra_hint=constraint_hints.get(name),
                        lang=lang,
                    )
                for name in ask_fields
            ]
            if lang == "fr":
                msg = (
                    "Aucune option de tarification ne correspond aux variables fournies pour le service "
                    f"{linea.servicio_id}. Verifiez les valeurs et indiquez-les de nouveau."
                )
            elif lang == "en":
                msg = (
                    "No pricing option matches the variables provided for service "
                    f"{linea.servicio_id}. Please review the values and provide them again."
                )
            else:
                msg = (
                    "Ninguna opción de pricing coincide con las variables proporcionadas para el servicio "
                    f"{linea.servicio_id}. Revisa los valores e indícalos de nuevo."
                )
            cot_out = CotizacionOut(
                currency=currency,
                total=0,
                servicios_solicitados=[],
                mensaje_resumen=None,
            )
            return CrearCotizacionResponse(
                status="need_more_data",
                empresa_id=empresa_id,
                cotizacion=cot_out,
                message_to_user=msg,
                message=msg,
                ask_spec="\n".join(ask_items) if ask_items else None,
                missing=ask_fields,
            )
        except PricingAmbiguousError as e:
            currency = currency or payload.currency or "EUR"
            param_specs = pricing_params.param_specs or []
            ask_fields = [ps.name for ps in param_specs if getattr(ps, "name", None)]
            applies_when_fields = sorted(
                {
                    var_name
                    for op, pf_ast in opciones_with_ast
                    for var_name in (_get_applies_when(op, pf_ast) or {}).keys()
                    if isinstance(var_name, str) and var_name
                }
            )
            if applies_when_fields:
                ask_fields = [name for name in ask_fields if name in applies_when_fields] or applies_when_fields
            if not ask_fields:
                ask_fields = sorted(set(line_variables.keys()) or required_vars)
            constraint_hints = {
                name: _constraint_hint_from_applies_when(opciones_with_ast, name)
                for name in ask_fields
            }
            ask_items = [
                    _build_ask_item(
                        servicio_id=linea.servicio_id,
                        field_name=name,
                        instruction=(
                            f"Precisez la valeur de {name}" if lang == "fr"
                            else f"Clarify the value of {name}" if lang == "en"
                            else f"Aclara el valor de {name}"
                        ),
                        pricing_params=pricing_params,
                        extra_hint=constraint_hints.get(name),
                        lang=lang,
                    )
                for name in ask_fields
            ]
            if lang == "fr":
                msg = (
                    "Il existe plus d'une option de tarification possible avec les variables actuelles pour le service "
                    f"{linea.servicio_id}. Precisez les valeurs pour lever l'ambiguite. Detail : {e}"
                )
            elif lang == "en":
                msg = (
                    "There is more than one possible pricing option with the current variables for service "
                    f"{linea.servicio_id}. Clarify the values to disambiguate. Detail: {e}"
                )
            else:
                msg = (
                    "Hay más de una opción de pricing posible con las variables actuales para el servicio "
                    f"{linea.servicio_id}. Aclara los valores para desambiguar. Detalle: {e}"
                )
            cot_out = CotizacionOut(
                currency=currency,
                total=0,
                servicios_solicitados=[],
                mensaje_resumen=None,
            )
            return CrearCotizacionResponse(
                status="need_more_data",
                empresa_id=empresa_id,
                cotizacion=cot_out,
                message_to_user=msg,
                message=msg,
                ask_spec="\n".join(ask_items) if ask_items else None,
                missing=ask_fields,
            )

        if _is_manual_quote_option(opcion, pf_ast):
            currency = currency or payload.currency or "EUR"
            servicio_nombre = (servicio.nombre or "").strip() or "N/D"
            opcion_nombre = (
                (pf_ast.metadata.option_name if pf_ast.metadata else None)
                or opcion.descripcion
                or "N/D"
            )
            if lang == "fr":
                msg = (
                    "Il n'y a pas de tarif automatique disponible pour cette option. "
                    "Je vais transmettre votre demande a une personne de l'equipe pour un devis manuel."
                )
            elif lang == "en":
                msg = (
                    "There is no automatic rate available for this option. "
                    "I will forward your case to a team member for a manual quote."
                )
            else:
                msg = (
                    "Para esta opción no hay tarifa automática disponible. "
                    "Voy a derivar tu caso a una persona del equipo para cotización manual."
                )
            summary = (
                "Cotización manual requerida por opción marcada como 'A conversar'. "
                f"Servicio={servicio_nombre} [id={linea.servicio_id}]. "
                f"Opción={opcion_nombre} [id={opcion.id}]. "
                f"Variables={_format_variables(line_variables)}."
            )
            cot_out = CotizacionOut(
                currency=currency,
                total=0,
                servicios_solicitados=[],
                mensaje_resumen=None,
            )
            return CrearCotizacionResponse(
                status="error",
                empresa_id=empresa_id,
                cotizacion=cot_out,
                message_to_user=msg,
                message=msg,
                ask_spec=None,
                missing=[],
                needs_human=True,
                help_request_summary=summary,
            )

        if _is_empty_formula(pf_ast.formula):
            currency = currency or payload.currency or "EUR"
            if lang == "fr":
                msg = (
                    "Il n'y a pas de tarif automatique disponible pour les valeurs indiquees. "
                    "Je vais transmettre votre demande a une personne de l'equipe pour un devis manuel."
                )
            elif lang == "en":
                msg = (
                    "There is no automatic rate available for the provided values. "
                    "I will forward your case to a team member for a manual quote."
                )
            else:
                msg = (
                    "Para los valores indicados no hay tarifa automática disponible. "
                    "Voy a derivar tu caso a una persona del equipo para cotización manual."
                )
            servicio_nombre = (servicio.nombre or "").strip() or "N/D"
            opcion_nombre = (
                (pf_ast.metadata.option_name if pf_ast.metadata else None)
                or opcion.descripcion
                or "N/D"
            )
            summary = (
                "Cotización manual requerida por opción sin fórmula automática. "
                f"Servicio={servicio_nombre} [id={linea.servicio_id}]. "
                f"Opción={opcion_nombre} [id={opcion.id}]. "
                f"Variables={_format_variables(line_variables)}."
            )
            cot_out = CotizacionOut(
                currency=currency,
                total=0,
                servicios_solicitados=[],
                mensaje_resumen=None,
            )
            return CrearCotizacionResponse(
                status="error",
                empresa_id=empresa_id,
                cotizacion=cot_out,
                message_to_user=msg,
                message=msg,
                ask_spec=None,
                missing=[],
                needs_human=True,
                help_request_summary=summary,
            )

        base_formula = ServicePricingFormula(
            currency=pf_ast.currency,
            constants=pf_ast.constants,
            formula=pf_ast.formula,
            metadata=pf_ast.metadata,
        )
        currency = base_formula.currency or currency

        try:
            base_result = _eval_formula(base_formula, line_variables)
        except PricingEvalError as exc:
            currency = currency or payload.currency or "EUR"
            if lang == "fr":
                msg = (
                    "Je n'ai pas pu calculer le tarif automatique avec les donnees recues. "
                    "Je vais transmettre votre demande a une personne de l'equipe pour un devis manuel."
                )
            elif lang == "en":
                msg = (
                    "I could not calculate the automatic rate with the provided data. "
                    "I will forward your case to a team member for a manual quote."
                )
            else:
                msg = (
                    "No pude calcular la tarifa automática con los datos recibidos. "
                    "Voy a derivar tu caso a una persona del equipo para cotización manual."
                )
            servicio_nombre = (servicio.nombre or "").strip() or "N/D"
            opcion_nombre = (
                (pf_ast.metadata.option_name if pf_ast.metadata else None)
                or opcion.descripcion
                or "N/D"
            )
            summary = (
                "Cotización manual requerida por error de evaluación de pricing. "
                f"Servicio={servicio_nombre} [id={linea.servicio_id}]. "
                f"Opción={opcion_nombre} [id={opcion.id}]. "
                f"Error={str(exc)}. Variables={_format_variables(line_variables)}."
            )
            cot_out = CotizacionOut(
                currency=currency,
                total=0,
                servicios_solicitados=[],
                mensaje_resumen=None,
            )
            return CrearCotizacionResponse(
                status="error",
                empresa_id=empresa_id,
                cotizacion=cot_out,
                message_to_user=msg,
                message=msg,
                ask_spec=None,
                missing=[],
                needs_human=True,
                help_request_summary=summary,
            )
        # Conserva las variables (incluyendo post_pricing_params) para que el predicado post pueda evaluarlas.
        base_result = dict(base_result)
        base_result["variables"] = dict(line_variables)
        result_post = _apply_post_rule(post_rule, base_result)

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
            variables=line_variables,
            quantity=linea.quantity,
            currency=currency or payload.currency,
            constants=base_formula.constants,
            base_result=base_result,
            final_total=total_line,
        )
        post_desc = _describe_post_adjustment(post_rule, base_result, result_post)
        if post_desc:
            explicacion = f"{explicacion} Ajuste post-pricing: {post_desc}."

        # Mensaje legible con parámetros asignados
        var_desc = {
            ps.name: (ps.description or _humanize_param_name(ps.name))
            for ps in (pricing_params.param_specs or [])
        }
        vars_render = []
        for name in sorted(line_variables.keys()):
            label = var_desc.get(name, _humanize_param_name(name))
            vars_render.append(f"{label}: {line_variables[name]!r}")
        if vars_render:
            mensaje_linea = f"{opcion.descripcion}. Parámetros: {', '.join(vars_render)}."
        else:
            mensaje_linea = opcion.descripcion

        lineas_out.append(
            CotizacionLineaOut(
                servicio_id=linea.servicio_id,
                opcion_servicio_id=str(opcion.id),
                cantidad=linea.quantity,
                total=total_line,
                mensaje=mensaje_linea,
                explicacion=explicacion,
            )
        )
        line_details.append(
            {
                "servicio_id": linea.servicio_id,
                "variables": dict(line_variables),
                "total": total_line,
                "applies_when": (_get_applies_when(opcion, pf_ast) or {}),
            }
        )

        total += total_line if isinstance(total_line, (int, float)) else 0

    # Si faltan variables requeridas, devolver need_more_data sin devolver cálculos parciales
    if missing_all:
        currency = currency or payload.currency or "EUR"
        lines_text = []
        ask_items: List[str] = []
        flat_missing: List[str] = []
        for sid, miss in missing_all:
            flat_missing.extend(miss)
            lines_text.append(f"{sid}: {', '.join(miss)}")
            pricing_params_for_sid: Optional[PricingParams] = None
            if isinstance(service_ctx.get(sid), dict):
                pricing_params_for_sid = service_ctx[sid].get("pricing_params")
            for m in miss:
                ask_items.append(
                    _build_ask_item(
                        servicio_id=sid,
                        field_name=m,
                        instruction=(
                            f"Indiquez une valeur pour {m}" if lang == "fr"
                            else f"Provide a value for {m}" if lang == "en"
                            else f"Proporciona valor para {m}"
                        ),
                        pricing_params=pricing_params_for_sid,
                        lang=lang,
                    )
                )

        if lang == "fr":
            msg = "Des parametres de tarification sont manquants : " + "; ".join(lines_text)
        elif lang == "en":
            msg = "Pricing parameters are missing: " + "; ".join(lines_text)
        else:
            msg = "Faltan parámetros de pricing: " + "; ".join(lines_text)
        ask_spec = "\n".join(ask_items) if ask_items else None

        cot_out = CotizacionOut(
            currency=currency,
            total=0,
            servicios_solicitados=[],
            mensaje_resumen=None,
        )
        # post_tools usa "message" para construir ask_spec si falta ask_spec explícito.
        return CrearCotizacionResponse(
            status="need_more_data",
            empresa_id=empresa_id,
            cotizacion=cot_out,
            message_to_user=msg,
            message=msg,
            ask_spec=ask_spec,
            missing=flat_missing,
        )

    currency = currency or payload.currency or "EUR"

    mensaje_resumen = _build_quote_summary_message(
        lang=lang,
        currency=currency,
        total=total,
        line_details=line_details,
    )

    cot_out = CotizacionOut(
        currency=currency,
        total=total,
        servicios_solicitados=lineas_out,
        mensaje_resumen=mensaje_resumen,
    )

    msg_user = _build_quote_confirmation_message(
        lang=lang,
        currency=currency,
        total=total,
        line_details=line_details,
    )

    return CrearCotizacionResponse(
        empresa_id=empresa_id,
        cotizacion=cot_out,
        message_to_user=msg_user,
        message=None,
    )
