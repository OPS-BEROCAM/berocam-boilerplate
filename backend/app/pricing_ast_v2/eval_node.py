from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Union, List

Number = Union[int, float]


@dataclass
class EvalContext:
    """Contexto de evaluación del AST.

    - variables: valores procedentes de la conversación o del backend.
    - constants: valores fijos definidos en la fórmula de pricing.
    """

    variables: Dict[str, Any]
    constants: Dict[str, Any]


class PricingEvalError(Exception):
    """Error específico de evaluación de pricing."""


def _resolve_name(name: str, ctx: EvalContext) -> Any:
    if name in ctx.variables:
        return ctx.variables[name]
    if name in ctx.constants:
        return ctx.constants[name]
    raise PricingEvalError(f"Nombre '{name}' no encontrado en variables ni constantes.")


def _as_number(value: Any, context: str = "") -> Number:
    if isinstance(value, (int, float)):
        return value
    raise PricingEvalError(f"Se esperaba número en {context}, recibido: {type(value)} ({value!r})")


def _as_bool(value: Any, context: str = "") -> bool:
    if isinstance(value, bool):
        return value
    raise PricingEvalError(f"Se esperaba boolean en {context}, recibido: {type(value)} ({value!r})")


def eval_node(node: Any, ctx: EvalContext) -> Any:
    """Evalúa un nodo del AST de forma recursiva."""

    # Literales
    if isinstance(node, (int, float, bool)):
        return node

    # Referencias
    if isinstance(node, str):
        return _resolve_name(node, ctx)

    if not isinstance(node, dict) or len(node) != 1:
        raise PricingEvalError(f"Nodo de AST no soportado: {node!r}")

    op, value = next(iter(node.items()))

    if op == "sum":
        if not isinstance(value, list):
            raise PricingEvalError("'sum' espera una lista de nodos.")
        total: Number = 0
        for child in value:
            total += _as_number(eval_node(child, ctx), "sum")
        return total

    if op == "mul":
        if not isinstance(value, list):
            raise PricingEvalError("'mul' espera una lista de nodos.")
        result: Number = 1
        for child in value:
            result *= _as_number(eval_node(child, ctx), "mul")
        return result

    if op == "sub":
        if not isinstance(value, list) or len(value) != 2:
            raise PricingEvalError("'sub' espera una lista de dos nodos.")
        a = _as_number(eval_node(value[0], ctx), "sub:a")
        b = _as_number(eval_node(value[1], ctx), "sub:b")
        return a - b

    if op == "div":
        if not isinstance(value, list) or len(value) != 2:
            raise PricingEvalError("'div' espera una lista de dos nodos.")
        a = _as_number(eval_node(value[0], ctx), "div:a")
        b = _as_number(eval_node(value[1], ctx), "div:b")
        if b == 0:
            raise PricingEvalError("División por cero.")
        return a / b

    if op == "if":
        if not isinstance(value, list) or len(value) != 3:
            raise PricingEvalError("'if' espera una lista de tres nodos: [cond, then, else].")
        cond = _as_bool(eval_node(value[0], ctx), "if:cond")
        return eval_node(value[1], ctx) if cond else eval_node(value[2], ctx)

    if op == "max":
        if not isinstance(value, list):
            raise PricingEvalError("'max' espera una lista de nodos.")
        nums: List[Number] = [_as_number(eval_node(child, ctx), "max") for child in value]
        if not nums:
            raise PricingEvalError("'max' no puede recibir lista vacía.")
        return max(nums)

    if op == "min":
        if not isinstance(value, list):
            raise PricingEvalError("'min' espera una lista de nodos.")
        nums: List[Number] = [_as_number(eval_node(child, ctx), "min") for child in value]
        if not nums:
            raise PricingEvalError("'min' no puede recibir lista vacía.")
        return min(nums)

    if op == "round":
        if not isinstance(value, list) or len(value) != 2:
            raise PricingEvalError("'round' espera [valor, decimales].")
        val = _as_number(eval_node(value[0], ctx), "round:valor")
        decimals = _as_number(eval_node(value[1], ctx), "round:decimales")
        return round(val, int(decimals))

    if op == "percent":
        if not isinstance(value, list) or len(value) != 2:
            raise PricingEvalError("'percent' espera [base, pct].")
        base = _as_number(eval_node(value[0], ctx), "percent:base")
        pct = _as_number(eval_node(value[1], ctx), "percent:pct")
        return base * pct

    raise PricingEvalError(f"Operador de AST no soportado: {op!r}")
