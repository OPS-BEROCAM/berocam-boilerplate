from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Optional, Union, ClassVar, Tuple

from pydantic import BaseModel, Field, validator, root_validator


Number = Union[int, float]


class VariableType(str, Enum):
    NUMBER = "number"
    BOOLEAN = "boolean"
    STRING = "string"


class ParamKind(str, Enum):
    INTEGER = "integer"
    NUMBER = "number"
    CHOICE = "choice"
    BOOLEAN = "boolean"
    STRING = "string"


class VariableDef(BaseModel):
    """Definición de variable de tarificación (a nivel de Servicio)."""

    name: str
    type: VariableType
    required: bool = True
    source: str = Field(
        "user",
        description="user|backend|mixed; pista sobre quién aporta el valor.",
    )
    default_from: str = Field(
        "none",
        description="none|recurso|zona|otro; pista para lógica de backend.",
    )


class ParamSpec(BaseModel):
    """Metadatos de cómo preguntar/validar un parámetro (alineado con el prompt)."""

    name: str
    description: Optional[str] = None
    kind: ParamKind = ParamKind.NUMBER
    required: bool = True
    min: Optional[Number] = None
    max: Optional[Number] = None
    values: Optional[List[Union[str, Number]]] = None

    @root_validator(pre=True)
    def _compat_old_fields(cls, values):  # type: ignore[override]
        """
        Compatibilidad con formato anterior: allowed_values/min_value/max_value.
        """
        data = dict(values)
        if "values" not in data and "allowed_values" in data:
            data["values"] = data.get("allowed_values")
        if "min" not in data and "min_value" in data:
            data["min"] = data.get("min_value")
        if "max" not in data and "max_value" in data:
            data["max"] = data.get("max_value")
        return data


class PricingMetadata(BaseModel):
    """Metadatos generales de una fórmula de pricing de opción."""

    option_name: Optional[str] = None
    source_text: Optional[str] = None
    description: Optional[str] = None
    description: Optional[str] = None


Node = Any  # Nodo del AST de fórmula


import re
from pydantic import BaseModel, Field, validator
from typing import List


class PricingParams(BaseModel):
    """Especificación de parámetros de tarificación a nivel de Servicio.

    Se guarda en Servicio.pricing_params.
    """

    servicio_id: str
    currency: str = "EUR"
    variables: List[VariableDef] = Field(default_factory=list)
    param_specs: List[ParamSpec] = Field(default_factory=list)

    @validator("variables")
    def _check_variables_no_derived_symbols(cls, v: List["VariableDef"]):
        """
        Valida contrato: inputs min/max prohibidos; los rangos van en applies_when.
        """
        for var in v or []:
            name = (var.name or "").strip().lower()

            # prohibir *_min/_max (los rangos van en applies_when)
            if re.search(r"(^min_|^max_|_min$|_max$)", name):
                raise ValueError(
                    f"Variable '{var.name}' inválida: inputs min/max prohibidos; los rangos van en applies_when."
                )

        return v

    @validator("param_specs", always=True)
    def _check_param_specs_names(cls, v, values):
        var_names = {var.name for var in values.get("variables", [])}
        for ps in v or []:
            if ps.name not in var_names:
                raise ValueError(f"ParamSpec.name '{ps.name}' no está en variables")
        return v



class PricingFormulaAST(BaseModel):
    """Fórmula de pricing determinista a nivel de OpcionServicio.

    Se guarda en OpcionServicio.pricing_formula_ast.
    """

    opcion_servicio_id: str
    currency: str = "EUR"
    applies_when: Dict[str, Any] = Field(default_factory=dict)
    constants: Dict[str, Union[Number, bool, str]] = Field(default_factory=dict)
    formula: Node
    metadata: Optional[PricingMetadata] = None


class ServicePricingFormula(BaseModel):
    """Fórmula única de pricing a nivel de Servicio (selección y cálculo)."""

    currency: str = "EUR"
    constants: Dict[str, Union[Number, bool, str]] = Field(default_factory=dict)
    formula: Node
    metadata: Optional[PricingMetadata] = None


class PostPricingParams(BaseModel):
    """Parámetros usados solo para ajustes post-pricing."""

    variables: List[VariableDef] = Field(default_factory=list)
    param_specs: List[ParamSpec] = Field(default_factory=list)


class PostPricingFormula(BaseModel):
    """Fórmula de ajustes posteriores al precio base."""

    currency: str = "EUR"
    constants: Dict[str, Union[Number, bool, str]] = Field(default_factory=dict)
    formula: Node
    metadata: Optional[PricingMetadata] = None


class Inconsistencia(BaseModel):
    code: str
    message: str
    severity: str  # info|warning|error
    affects_pricing: bool
    suggested_action: Optional[str] = None


class AConversarDefinition(BaseModel):
    means: str
    unit_price_policy: str
    total_policy: str
    requires_explicit_approval: bool = True


class AConversar(BaseModel):
    definition: AConversarDefinition
    reasons: List[str] = Field(default_factory=list)


class ServicePricingAST(BaseModel):
    """AST combinado de pricing (parámetros + fórmula) a nivel Servicio."""

    servicio_id: str
    pricing_params: PricingParams
    pricing_formula: ServicePricingFormula
    post_pricing_params: PostPricingParams
    post_pricing_formula: PostPricingFormula
    inconsistencias: List[Inconsistencia] = Field(default_factory=list)
    a_conversar: Optional[AConversar] = None


class CompiledPricingRule(BaseModel):
    """Fórmula compilada en memoria para una opción concreta."""

    empresa_id: str
    servicio_id: str
    opcion_servicio_id: str
    currency: str

    constants: Dict[str, Union[Number, bool, str]]
    formula: Node
    metadata: Optional[PricingMetadata] = None
    version: int = 1

    class Config:
        arbitrary_types_allowed = True


def load_compiled_pricing_rule(
    ast_data: Dict[str, Any],
    empresa_id: Union[str, int],
    servicio_id: Union[str, int],
    opcion_servicio_id: Union[str, int],
    version: int = 1,
) -> CompiledPricingRule:
    """Convierte un dict (OpcionServicio.pricing_formula_ast) en un CompiledPricingRule."""
    formula_ast = PricingFormulaAST.model_validate(ast_data)
    return CompiledPricingRule(
        empresa_id=str(empresa_id),
        servicio_id=str(servicio_id),
        opcion_servicio_id=str(opcion_servicio_id),
        currency=formula_ast.currency,
        constants=formula_ast.constants,
        formula=formula_ast.formula,
        metadata=formula_ast.metadata,
        version=version,
    )
