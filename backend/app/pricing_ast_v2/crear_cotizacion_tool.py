from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Union

from pydantic import BaseModel, Field, validator
from sqlalchemy.orm import Session

from .models_pricing import CompiledPricingRule, load_compiled_pricing_rule
from .eval_node import EvalContext, eval_node, PricingEvalError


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
    opcion_servicio_id: str
    descripcion_opcion: Optional[str]
    quantity: int
    unit_price: Number
    total_line: Number


class CrearCotizacionResponse(BaseModel):
    cotizacion_id: str
    estado: str
    empresa_id: str
    servicio_id: str
    cliente_id: str
    direccion_id: Optional[str]
    currency: str
    subtotal: Number
    total: Number
    lineas: List[CotizacionLineaResumen]
    flags: List[str] = Field(default_factory=list)
    mensaje_resumen: str


def _load_compiled_rule_from_db(
    db: Session,
    empresa_id: str,
    servicio_id: str,
    opcion_servicio_id: str,
) -> CompiledPricingRule:
    """Carga y compila una fórmula de pricing desde la base de datos."""
    from app.models.servicio import Servicio  # type: ignore
    from app.models.opcion_servicio import OpcionServicio  # type: ignore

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


def crear_cotizacion_tool(
    payload: CrearCotizacionRequest,
    db: Session,
    cache: Optional[PricingRuleCache] = None,
) -> CrearCotizacionResponse:
    """Tool de negocio: calcula precios con AST y crea una cotización.

    Debe ser expuesta como tool del agente conversacional.
    """
    from app.models.cotizacion import Cotizacion, CotizacionLinea  # type: ignore
    from app.models.opcion_servicio import OpcionServicio  # type: ignore

    empresa_id = payload.empresa_id
    servicio_id = payload.servicio_id
    currency = payload.currency

    lineas_resumen: List[CotizacionLineaResumen] = []
    global_flags: List[str] = []
    subtotal: Number = 0

    # 1) Calcular precios por línea
    for linea in payload.lineas:
        rule = _get_compiled_rule(db, empresa_id, servicio_id, linea.opcion_servicio_id, cache)

        if rule.currency != currency:
            raise ValueError(f"Moneda de la regla ({rule.currency}) distinta de la petición ({currency}).")

        ctx = EvalContext(
            variables=dict(linea.variables or {}),
            constants=dict(rule.constants or {}),
        )

        # Aquí podrías completar variables de backend (festivo, fin_de_semana, etc.) antes de evaluar.

        try:
            unit_price = eval_node(rule.formula, ctx)
        except PricingEvalError as exc:  # noqa: BLE001
            raise ValueError(
                f"Error evaluando precio para opcion_servicio {linea.opcion_servicio_id}: {exc}"
            ) from exc

        total_line = unit_price * linea.quantity
        subtotal += total_line

        # Descripción de la opción (para el resumen)
        opcion = db.query(OpcionServicio).filter(OpcionServicio.id == linea.opcion_servicio_id).one()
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

        if rule.metadata and rule.metadata.flags:
            for flag in rule.metadata.flags:
                if flag not in global_flags:
                    global_flags.append(flag)

    total = subtotal

    # 2) Persistir cotización y líneas
    cot = Cotizacion(
        empresa_id=empresa_id,
        servicio_id=servicio_id,
        cliente_id=payload.cliente_id,
        direccion_id=payload.direccion_id,
        currency=currency,
        subtotal=subtotal,
        total=total,
        estado="pendiente",
        canal=payload.canal,
        observaciones=payload.observaciones,
    )
    db.add(cot)
    db.flush()  # para tener cot.id

    for lr, linea in zip(lineas_resumen, payload.lineas, strict=False):
        cl = CotizacionLinea(
            cotizacion_id=cot.id,
            opcion_servicio_id=linea.opcion_servicio_id,
            quantity=linea.quantity,
            unit_price=lr.unit_price,
            total_line=lr.total_line,
            variables=linea.variables,  # guardamos el contexto de tarificación
        )
        db.add(cl)

    db.commit()
    db.refresh(cot)

    mensaje_resumen = (
        f"Cotización creada con total {total} {currency} para {len(lineas_resumen)} línea(s) de servicio."
    )

    return CrearCotizacionResponse(
        cotizacion_id=str(cot.id),
        estado=cot.estado,
        empresa_id=empresa_id,
        servicio_id=servicio_id,
        cliente_id=payload.cliente_id,
        direccion_id=payload.direccion_id,
        currency=currency,
        subtotal=subtotal,
        total=total,
        lineas=lineas_resumen,
        flags=global_flags,
        mensaje_resumen=mensaje_resumen,
    )
