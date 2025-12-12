from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Union
from uuid import uuid4

from pydantic import BaseModel, Field, validator
from sqlalchemy.orm import Session

from .models_pricing import CompiledPricingRule, load_compiled_pricing_rule
from .eval_node import EvalContext, eval_node, PricingEvalError
from app.models.opcion_servicio import OpcionServicio 

Number = Union[int, float]


@dataclass
class PricingRuleCache:
    """Caché simple en memoria para fórmulas de pricing por opción."""

    store: Dict[str, CompiledPricingRule]

    def __init__(self) -> None:
        self.store = {}

    @staticmethod
    def _key(empresa_id: str, opcion_servicio_id: str) -> str:
        return f"{empresa_id}:{opcion_servicio_id}"

    def get(self, empresa_id: str, opcion_servicio_id: str) -> Optional[CompiledPricingRule]:
        return self.store.get(self._key(empresa_id, opcion_servicio_id))

    def set(self, rule: CompiledPricingRule) -> None:
        self.store[self._key(rule.empresa_id, rule.opcion_servicio_id)] = rule

    def invalidate(self, empresa_id: str, opcion_servicio_id: str) -> None:
        self.store.pop(self._key(empresa_id, opcion_servicio_id), None)


class CrearCotizacionLineaInput(BaseModel):
    opcion_servicio_id: str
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


class CotizacionLineaResumen(BaseModel):
    """
    Resumen interno por línea (para construir mensaje o depurar).
    """
    opcion_servicio_id: str
    descripcion_opcion: Optional[str]
    quantity: int
    unit_price: Number
    total_line: Number
    
class CotizacionLineaOut(BaseModel):
    """
    Línea de cotización compatible con CotizacionLineaIn del grafo.
    """
    servicio_id: str
    opcion_servicio_id: str
    cantidad: int
    total: Number
    mensaje: Optional[str] = None
    
class CotizacionOut(BaseModel):
    """
    Estructura de cotización compatible con CotizacionIn:
      - currency
      - total
      - lineas
      - mensaje_resumen
    """
    currency: str
    total: Number
    lineas: List[CotizacionLineaOut]
    mensaje_resumen: Optional[str] = None

class CrearCotizacionResponse(BaseModel):
    """
    Respuesta de la tool de cotización.

    - status: "ok" por defecto, para que el post_tool_handler pueda comprobarlo.
    - empresa_id, servicio_id: contexto.
    - cotizacion: estructura equivalente a CotizacionIn.
    - flags: flags agregados desde metadata de las reglas (p.ej. requires_explicit_approval).
    """
    status: str = "ok"
    empresa_id: str
    servicio_id: str
    cotizacion: CotizacionOut
    flags: List[str] = Field(default_factory=list)


def _load_compiled_rule_from_db(
    db: Session,
    empresa_id: str,
    servicio_id: str,
    opcion_servicio_id: str,
) -> CompiledPricingRule:
    """Carga y compila una fórmula de pricing desde la base de datos."""
    from app.models.servicio import Servicio  
    from app.models.opcion_servicio import OpcionServicio 

    # Verificamos que la opción pertenece al servicio y empresa
    servicio = (
        db.query(Servicio)
        .filter(Servicio.id == servicio_id, Servicio.empresa_id == empresa_id)
        .one()
    )

    opcion = (
        db.query(OpcionServicio)
        .filter(
            OpcionServicio.id == opcion_servicio_id,
            OpcionServicio.servicio_id == servicio.id,
        )
        .one()
    )

    if not opcion.pricing_formula_ast:
        raise ValueError("La OpcionServicio no tiene 'pricing_formula_ast' compilada.")

    version = getattr(opcion, "pricing_formula_version", 1)
    ast_data = opcion.pricing_formula_ast

    return load_compiled_pricing_rule(
        ast_data=ast_data,
        empresa_id=empresa_id,
        servicio_id=servicio_id,
        opcion_servicio_id=opcion_servicio_id,
        version=version,
    )


def _get_compiled_rule(
    db: Session,
    empresa_id: str,
    servicio_id: str,
    opcion_servicio_id: str,
    cache: Optional[PricingRuleCache],
) -> CompiledPricingRule:
    if cache:
        cached = cache.get(empresa_id, opcion_servicio_id)
        if cached:
            return cached

    rule = _load_compiled_rule_from_db(db, empresa_id, servicio_id, opcion_servicio_id)

    if cache:
        cache.set(rule)

    return rule


# ------------------------------------------------------------------
# Helpers: evaluación de fórmulas AST
# ------------------------------------------------------------------


def _eval_formula_with_ctx(node: Any, ctx: EvalContext) -> Any:
    """
    Evalúa un nodo de fórmula con un contexto dado.

    - Si es str → se evalúa como expresión (mul(...), if(...), etc.).
    - Si es dict → se evalúa cada campo y se va inyectando en ctx.variables
      para que pueda ser reutilizado más adelante
      (por ejemplo: total → descuento_aplicado → precio_final).
    - Si es list → se evalúa cada elemento.
    """
    if isinstance(node, str):
        # Expresión simple
        return eval_node(node, ctx)

    if isinstance(node, dict):
        # Diccionario de campos calculados
        results: Dict[str, Any] = {}
        for key, child in node.items():
            value = _eval_formula_with_ctx(child, ctx)
            results[key] = value
            # Hacemos que el resultado quede disponible como variable para
            # siguientes expresiones
            ctx.variables[key] = value
        return results

    if isinstance(node, list):
        return [_eval_formula_with_ctx(child, ctx) for child in node]

    # Literal / otro tipo
    return node


def _extract_unit_price_from_result(result: Any) -> Optional[Number]:
    """
    A partir del resultado de la fórmula (número o dict),
    intenta obtener el precio unitario.

    Estrategia:
      - Si es número → lo usamos directamente.
      - Si es dict → buscamos en orden de prioridad:
          precio_final, precio_total, total, importe, amount, price
      - Si es lista → buscamos el primer numérico recursivamente.
    """
    if isinstance(result, (int, float)):
        return result

    if isinstance(result, dict):
        candidates = ["precio_final", "precio_total", "total", "importe", "amount", "price"]
        for key in candidates:
            val = result.get(key)
            if isinstance(val, (int, float)):
                return val
        # Fallback: primer valor numérico en el dict
        for val in result.values():
            if isinstance(val, (int, float)):
                return val

    if isinstance(result, list):
        for item in result:
            up = _extract_unit_price_from_result(item)
            if up is not None:
                return up

    return None


def crear_cotizacion_tool(
    payload: CrearCotizacionRequest,
    db: Session,
    cache: Optional[PricingRuleCache] = None,
) -> CrearCotizacionResponse:
    """
    Tool de negocio: calcula precios con AST y devuelve una COTIZACIÓN.
    Debe ser expuesta como tool del agente conversacional.

    - Lee la fórmula compilada por opción (desde OpcionServicio.pricing_formula_ast).
    - Evalúa el precio unitario con eval_node(rule.formula, ctx).
    - Construye una cotización compatible con CotizacionIn:
        {
          "currency": "...",
          "total": ...,
          "lineas": [
            {
              "servicio_id": <servicio_id>,
              "opcion_servicio_id": <uuid>,
              "cantidad": <int>,
              "total": <precio_total_linea>,
              "mensaje": <descripcion_opcion>,
            },
            ...
          ],
          "mensaje_resumen": "Texto explicando el precio al usuario"
        }
    """

    empresa_id = payload.empresa_id
    servicio_id = payload.servicio_id
    currency = payload.currency

    lineas_resumen: List[CotizacionLineaResumen] = []
    global_flags: List[str] = []
    total: Number = 0

    # 1) Calcular precios por línea (pero SIN persistir nada)
    for linea in payload.lineas:
        rule = _get_compiled_rule(db, empresa_id, servicio_id, linea.opcion_servicio_id, cache)

        if rule.currency != currency:
            raise ValueError(f"Moneda de la regla ({rule.currency}) distinta de la petición ({currency}).")

        ctx = EvalContext(
            variables=dict(linea.variables or {}),
            constants=dict(rule.constants or {}),
        )

        try:
            unit_price = eval_node(rule.formula, ctx)
        except PricingEvalError as exc:  # noqa: BLE001
            raise ValueError(
                f"Error evaluando precio para opcion_servicio {linea.opcion_servicio_id}: {exc}"
            ) from exc

        total_line = unit_price * linea.quantity
        total += total_line

        # Descripción de la opción (para mensaje de usuario)
        opcion = (
            db.query(OpcionServicio)
            .filter(OpcionServicio.id == linea.opcion_servicio_id)
            .one()
        )
        desc_opcion = opcion.descripcion

        lineas_resumen.append(
            CotizacionLineaResumen(
                opcion_servicio_id=linea.opcion_servicio_id,
                descripcion_opcion=desc_opcion,
                quantity=linea.quantity,
                unit_price=unit_price,
                total_line=total_line,
            )
        )

        # Agregar flags desde metadata (si los hay)
        if rule.metadata and rule.metadata.flags:
            for flag in rule.metadata.flags:
                if flag not in global_flags:
                    global_flags.append(flag)

    # 2) Construir estructura de cotización compatible con CotizacionIn
    lineas_out: List[CotizacionLineaOut] = []
    for lr, linea in zip(lineas_resumen, payload.lineas, strict=False):
        lineas_out.append(
            CotizacionLineaOut(
                servicio_id=servicio_id,
                opcion_servicio_id=linea.opcion_servicio_id,
                cantidad=linea.quantity,
                total=lr.total_line,
                mensaje=lr.descripcion_opcion,
            )
        )

    # Mensaje para el usuario
    if len(lineas_out) == 1:
        l0 = lineas_out[0]
        base_msg = f"El servicio tiene un precio total de {l0.total} {currency}."
        if l0.mensaje:
            mensaje_resumen = f"{l0.mensaje}. {base_msg}"
        else:
            mensaje_resumen = base_msg
    else:
        mensaje_resumen = f"Cotización para {len(lineas_out)} líneas de servicio, total {total} {currency}."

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
        flags=global_flags,
    )
