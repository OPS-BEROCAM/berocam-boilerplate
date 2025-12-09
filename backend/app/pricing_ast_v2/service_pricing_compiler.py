from __future__ import annotations

from typing import Any, Dict, List

from sqlalchemy.orm import Session

from .models_pricing import PricingParams, PricingFormulaAST


class LLMClientProtocol:
    """Interfaz mínima de cliente LLM para recompilar pricing."""

    def generate_json(self, prompt: str) -> Dict[str, Any]:
        raise NotImplementedError


def _build_prompt_for_formula(servicio, opcion_servicio) -> str:
    desc_serv = servicio.descripcion or ""
    desc_opt = opcion_servicio.descripcion or ""
    regla = opcion_servicio.regla_precio or ""
    currency = "EUR"  # TODO: si hay campo de moneda real, usarlo

    schema_hint = """
Devuelve EXCLUSIVAMENTE un JSON con este formato (sin texto adicional):

{
  "opcion_servicio_id": "string",
  "currency": "string",
  "constants": {
    "precio_hora_base": 15.0
  },
  "formula": { ... },
  "metadata": {
    "description": "string",
    "flags": ["requires_explicit_approval"]
  }
}
"""

    # Usamos ''' para el f-string externo y """ dentro para los bloques
    return f'''Eres un asistente especializado en diseñar fórmulas de tarificación deterministas.

Lee:
- la descripción del servicio,
- la descripción de una opción,
- la regla de precio en lenguaje natural,

y devuelve SOLO la fórmula de cálculo (constants + formula + metadata) en JSON.

Descripción del servicio:
"""{desc_serv}"""

Descripción de la opción de servicio:
"""{desc_opt}"""

Regla de precio en lenguaje natural:
"""{regla}"""

Restricciones:
- Usa solo operadores: sum, mul, sub, div, if, max, min, round, percent.
- Todas las referencias en formula deben ser constantes definidas en constants o variables externas como duracion_horas, urgente, fin_de_semana, festivo.
- No calcules ejemplos numéricos, solo define la regla.

Usa moneda por defecto: {currency}.

{schema_hint}
'''


def _build_prompt_for_pricing_params(servicio, variables_sugeridas: List[str]) -> str:
    desc_serv = servicio.descripcion or ""
    currency = "EUR"
    vars_list = ", ".join(sorted(set(variables_sugeridas))) or "(ninguna variable sugerida)"

    schema_hint = """
Devuelve EXCLUSIVAMENTE un JSON con este formato (sin texto adicional):

{
  "servicio_id": "string",
  "currency": "string",
  "variables": [
    {
      "name": "string",
      "type": "number|boolean|string",
      "required": true,
      "source": "user|backend|mixed",
      "default_from": "none|recurso|zona|otro"
    }
  ],
  "param_specs": [
    {
      "name": "string",
      "ask_user": true,
      "question": "string",
      "help_text": "string|null",
      "allowed_values": null,
      "min_value": null,
      "max_value": null,
      "inferred_from": "none|fecha_servicio|zona|cliente",
      "group": "tiempo|urgencia|zona|otro",
      "priority": 10
    }
  ]
}
"""

    return f'''Eres un asistente especializado en definir parámetros de tarificación para un servicio.

Lee la descripción del servicio y una lista de nombres de variables sugeridas,
y devuelve SOLO la especificación de parámetros de tarificación a nivel de servicio.

Descripción del servicio:
"""{desc_serv}"""

Variables sugeridas (puedes añadir otras si son razonables):
{vars_list}

Indicaciones:
- Define variables con nombre, tipo, si son required, y quién las aporta (user/backend/mixed).
- Para cada variable relevante para el diálogo, define ParamSpec con pregunta, ayuda y validaciones básicas.
- No inventes parámetros incompatibles con el servicio descrito.

Usa moneda por defecto: {currency}.

{schema_hint}
'''


def rebuild_pricing_for_servicio(
    db: Session,
    empresa_id: str,
    servicio_id: str,
    llm_client: LLMClientProtocol,
) -> Dict[str, Any]:
    """Recompila fórmulas de opciones y parámetros de tarificación de un Servicio.

    - Genera/actualiza OpcionServicio.pricing_formula_ast (+version).
    - Genera/actualiza Servicio.pricing_params (+version).
    """
    from app.models.servicio import Servicio  # type: ignore
    from app.models.opcion_servicio import OpcionServicio  # type: ignore

    servicio = (
        db.query(Servicio)
        .filter(Servicio.id == servicio_id, Servicio.empresa_id == empresa_id)
        .one()
    )

    opciones: List[OpcionServicio] = list(servicio.opciones)  # asumiendo relación .opciones
    resultado_opciones: List[Dict[str, Any]] = []
    variables_sugeridas: List[str] = []

    # 1) Recompilar fórmulas por opción
    for op in opciones:
        if not op.regla_precio:
            resultado_opciones.append(
                {
                    "opcion_servicio_id": str(op.id),
                    "pricing_formula_version": getattr(op, "pricing_formula_version", 0) or 0,
                    "status": "skip",
                    "error": "regla_precio vacía",
                }
            )
            continue

        prompt_formula = _build_prompt_for_formula(servicio, op)
        try:
            ast_dict = llm_client.generate_json(prompt_formula)
            formula_ast = PricingFormulaAST.parse_obj(ast_dict)
        except Exception as exc:  # noqa: BLE001
            resultado_opciones.append(
                {
                    "opcion_servicio_id": str(op.id),
                    "pricing_formula_version": getattr(op, "pricing_formula_version", 0) or 0,
                    "status": "error",
                    "error": str(exc),
                }
            )
            continue

        # Persistir fórmula
        op.pricing_formula_ast = formula_ast.dict()
        current_v = getattr(op, "pricing_formula_version", None) or 0
        op.pricing_formula_version = current_v + 1

        # Variables sugeridas: nombres string que aparecen en formula y no están en constants
        constants_keys = set(formula_ast.constants.keys())

        def _collect_names(node: Any):
            if isinstance(node, str):
                if node not in constants_keys:
                    variables_sugeridas.append(node)
            elif isinstance(node, dict):
                for child in node.values():
                    if isinstance(child, list):
                        for c in child:
                            _collect_names(c)
                    else:
                        _collect_names(child)

        _collect_names(formula_ast.formula)

        resultado_opciones.append(
            {
                "opcion_servicio_id": str(op.id),
                "pricing_formula_version": op.pricing_formula_version,
                "status": "ok",
                "error": None,
            }
        )

    # 2) Recompilar parámetros de servicio
    vars_sugeridas_unicas = sorted(set(variables_sugeridas))
    prompt_params = _build_prompt_for_pricing_params(servicio, vars_sugeridas_unicas)

    try:
        params_dict = llm_client.generate_json(prompt_params)
        pricing_params = PricingParams.parse_obj(params_dict)
    except Exception as exc:  # noqa: BLE001
        db.commit()
        return {
            "servicio_id": str(servicio.id),
            "pricing_params_version": getattr(servicio, "pricing_params_version", 0) or 0,
            "opciones": resultado_opciones,
            "status_pricing_params": "error",
            "error_pricing_params": str(exc),
        }

    servicio.pricing_params = pricing_params.dict()
    current_pp = getattr(servicio, "pricing_params_version", None) or 0
    servicio.pricing_params_version = current_pp + 1

    db.add(servicio)
    db.commit()

    return {
        "servicio_id": str(servicio.id),
        "pricing_params_version": servicio.pricing_params_version,
        "opciones": resultado_opciones,
        "status_pricing_params": "ok",
        "error_pricing_params": None,
    }
