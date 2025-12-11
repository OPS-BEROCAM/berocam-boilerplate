from __future__ import annotations

import re
from typing import Any, Dict, List, Set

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
    condiciones = servicio.condiciones_especiales or ""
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
- las condiciones especiales (pueden incluir descuentos o recargos),

y devuelve SOLO la fórmula de cálculo (constants + formula + metadata) en JSON.

Descripción del servicio:
"""{desc_serv}"""

Descripción de la opción de servicio:
"""{desc_opt}"""

Regla de precio en lenguaje natural:
"""{regla}"""

Condiciones especiales del servicio:
"""{condiciones}"""

Restricciones:
- Usa solo operadores: sum, mul, sub, div, if, max, min, round, percent.
- Todas las referencias en formula deben ser constantes definidas en constants o variables externas como duracion_horas, m2, num_banos, num_habitaciones, num_ventanas, urgente, fin_de_semana, festivo.
- Cuando la descripción o la regla mencione explícitamente elementos como baños, habitaciones, ventanas u otros componentes que puedan influir en el precio, define variables explícitas (por ejemplo: num_banos, num_habitaciones, num_ventanas) y utilízalas en la fórmula si afectan al precio (por ejemplo, recargos a partir de cierto número).
- Para servicios de limpieza de viviendas, si el texto indica que el precio incluye "hasta N baños" o condiciones similares, modela esa lógica con variables (por ejemplo num_banos) y funciones como max/min en lugar de asumir un precio totalmente fijo.
- No calcules ejemplos numéricos concretos, solo define la regla general.
- Si el precio es totalmente fijo para la opción y no depende de ninguna variable, puedes usar únicamente constantes en la fórmula.

Usa moneda por defecto: {currency}.

{schema_hint}
'''


def _build_prompt_for_pricing_params(
    servicio,
    opciones,
    variables_sugeridas: List[str],
) -> str:
    desc_serv = servicio.descripcion or ""
    condiciones = servicio.condiciones_especiales or ""
    currency = "EUR"
    vars_list = ", ".join(sorted(set(variables_sugeridas))) or "(ninguna variable sugerida)"

    # Resumen de opciones para que el LLM proponga variables “selectoras”
    opciones_text = "\n".join(
        f"- {getattr(op, 'nombre', op.id)}: {op.descripcion or ''} | regla_precio: {op.regla_precio or ''}"
        for op in opciones
    ) or "(sin opciones definidas)"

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

Tu objetivo es definir:
1) Los parámetros que permiten IDENTIFICAR qué opción de servicio corresponde (por ejemplo tipo_colchon, rango_m2, etc.).
2) Los parámetros que intervienen en el COSTE dentro de cada opción (por ejemplo m2, num_banos, urgencia).
3) Variables necesarias para aplicar DESCUENTOS definidos en las condiciones especiales.

Descripción del servicio:
"""{desc_serv}"""

Opciones de servicio disponibles (nombre, descripción, regla de precio):
{opciones_text}

Condiciones especiales del servicio (incluye posibles descuentos o promociones):
"""{condiciones}"""

Variables sugeridas detectadas a partir de las fórmulas
(USA ESTA LISTA COMO BASE, NO INVENTES NOMBRES NUEVOS SALVO PARA DESCUENTOS/PROMOCIONES CLARAMENTE DESCRITOS):
{vars_list}

Indicaciones:
- Utiliza PRINCIPALMENTE los nombres de la lista de "Variables sugeridas".
- NO definas variables nuevas que no aparezcan en esa lista, salvo que sean estrictamente necesarias para modelar:
  - un descuento, promoción o condición especial descrita explícitamente en "Condiciones especiales", o
  - una condición de selección de opción que aparezca claramente en las reglas de precio.
- No crees variables genéricas como num_banos, num_habitaciones, num_ventanas, etc. si:
  - no aparecen literalmente en las reglas de precio o descripciones, Y
  - no están en la lista de variables sugeridas.
- Define variables "selectoras" solo cuando sean necesarias para elegir la opción correcta, por ejemplo:
  - tipo_colchon con valores [cuna, twin, full, queen, king],
  - rango_m2 o m2 para diferenciar opciones por superficie,
  - otros criterios que se deduzcan de las descripciones.
- Define también variables de coste que se usen dentro de las fórmulas (por ejemplo m2, num_banos, duracion_horas, urgencia).
- Si las condiciones especiales describen descuentos por frecuencia, volumen u otras condiciones, define variables relacionadas
  (por ejemplo frecuencia, numero_servicios, aplicar_descuento_xxx) que luego pueda usar el motor de pricing.
- Para cada variable relevante para la conversación con el usuario, define un ParamSpec con:
  - pregunta clara en castellano,
  - texto de ayuda,
  - y validaciones básicas (rangos numéricos, allowed_values, etc.).
- Para variables de tipo "boolean":
  - deja "allowed_values" en null (NO uses [1, 0] ni ["sí", "no"]),
  - el motor ya tratará los booleanos como true/false.
- No inventes parámetros incompatibles con el servicio descrito.

Usa moneda por defecto: {currency}.

{schema_hint}
'''


# --- Utilidades para detectar variables reales en las fórmulas ---


_IDENT_RE = re.compile(r"[a-zA-Z_][a-zA-Z0-9_]*")

# Los nombres de funciones "built-in" que NO queremos tratar como variables
_BUILTIN_FUNCS: Set[str] = {
    "sum",
    "mul",
    "sub",
    "div",
    "if",
    "max",
    "min",
    "round",
    "percent",
}


def _is_number_literal(text: str) -> bool:
    text = text.strip()
    return bool(re.fullmatch(r"\d+(\.\d+)?", text))


def _extract_vars_from_expr(expr: str, constants_keys: Set[str]) -> Set[str]:
    """
    Extrae posibles nombres de variables desde una expresión textual del AST.

    - Ignora literales numéricos puros ("2800", "15", "12.5").
    - Ignora funciones built-in (sum, mul, ...).
    - Ignora nombres que están en constants.
    """
    if _is_number_literal(expr):
        return set()

    vars_found: Set[str] = set()

    for ident in _IDENT_RE.findall(expr):
        if ident in _BUILTIN_FUNCS:
            continue
        if ident in constants_keys:
            continue
        vars_found.add(ident)

    return vars_found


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
    from app.models.servicio import Servicio
    from app.models.opcion_servicio import OpcionServicio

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

        # Variables sugeridas: nombres que aparecen en las expresiones de formula
        # y que no son constantes ni funciones built-in.
        constants_keys = set(formula_ast.constants.keys())

        def _collect_names(node: Any) -> None:
            if isinstance(node, str):
                # El nodo string es una expresión, no un nombre "tal cual"
                for var in _extract_vars_from_expr(node, constants_keys):
                    variables_sugeridas.append(var)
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

    # CASO ESPECIAL: las fórmulas no usan ninguna variable -> dejamos pricing_params vacío y SOBREESCRIBIMOS lo anterior
    if not vars_sugeridas_unicas:
        logger = getattr(db, "logger", None)
        if logger:
            logger.info(
                "[pricing_rebuild] servicio %s sin variables en fórmulas, reseteando pricing_params",
                servicio.id,
            )
        empty_params = PricingParams(
            servicio_id=str(servicio.id),
            currency="EUR",
            variables=[],
            param_specs=[],
        )
        servicio.pricing_params = empty_params.dict()

        current_pp = getattr(servicio, "pricing_params_version", None) or 0
        servicio.pricing_params_version = current_pp + 1

        db.add(servicio)
        db.commit()

        return {
            "servicio_id": str(servicio.id),
            "pricing_params_version": servicio.pricing_params_version,
            "opciones": resultado_opciones,
            "status_pricing_params": "no_variables",
            "error_pricing_params": None,
        }

    # CASO NORMAL: sí hay variables detectadas -> dejamos que el LLM refine pricing_params
    prompt_params = _build_prompt_for_pricing_params(
        servicio,
        opciones,
        vars_sugeridas_unicas,
    )

    try:
        params_dict = llm_client.generate_json(prompt_params)
        pricing_params = PricingParams.parse_obj(params_dict)

        # --- Post-procesado fino: limpiar allowed_values de booleanos ---
        bool_var_names = {v.name for v in pricing_params.variables if v.type == "boolean"}
        for spec in pricing_params.param_specs:
            if spec.name in bool_var_names:
                # Nos aseguramos de que los boolean no tengan allowed_values tipo [1,0]
                spec.allowed_values = None

    except Exception as exc:  # noqa: BLE001
        # Aunque falle pricing_params, las fórmulas de opciones sí se habrán persistido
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
