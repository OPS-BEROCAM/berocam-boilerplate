from __future__ import annotations

import re
import json
from typing import Any, Dict, List, Set
from string import Template

from sqlalchemy.orm import Session
from app.utils.logger import logger
from app.services.servicio_catalog_readable import invalidate_business_catalog_cache

from .models_pricing import (
    PricingParams,
    PricingFormulaAST,
    PricingMetadata,
    PostPricingFormula,
    PostPricingParams,
)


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
    "option_name": "string",
    "source_text": "string"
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

from string import Template


def _build_prompt_for_service_pricing_ast(servicio, opciones) -> str:
    """
    Prompt builder (BASE PRICING ONLY, sin post_pricing_rule), afinado para GPT-4o-mini.

    Objetivos clave:
    - AST ejecutable y validable por backend.
    - SIN heurísticas de dominio.
    - SIN variables derivadas.
    - SIN normalize(...) en la salida.
    - currency y constants incluidos (Pydantic).
    """

    desc_serv = servicio.descripcion or ""
    nombre_serv = getattr(servicio, "nombre", "") or ""
    condiciones = servicio.condiciones_especiales or ""
    id_serv = getattr(servicio, "id", "") or ""

    opciones_text = "\n".join(
        f"- id={op.id}\n"
        f"  nombre={getattr(op, 'nombre', '')}\n"
        f"  descripcion={op.descripcion or ''}\n"
        f"  regla_precio={op.regla_precio or ''}"
        for op in opciones
    ) or "(sin opciones definidas)"

    prompt_template = r"""
Eres un asistente especializado en PRICING DETERMINISTA basado estrictamente en catálogo.

Devuelve EXCLUSIVAMENTE un ÚNICO JSON válido.
PROHIBIDO: texto adicional, markdown, comentarios, backticks o explicaciones fuera del JSON.

────────────────────────────────────────────────────────
OBJETIVO
────────────────────────────────────────────────────────

Generar un único JSON con:

1) pricing_params
   Variables necesarias como INPUT para:
   - seleccionar UNA opción válida (applies_when),
   - calcular el precio base (formula).

2) ast_price_formula
   LISTA con EXACTAMENTE UNA regla por cada opción del catálogo.
   Cada regla contiene SOLO:
   - opcion_servicio_id
   - currency
   - constants
   - applies_when
   - formula
   - metadata

   PROHIBIDO:
   - incluir "result"
   - incluir explicaciones en lenguaje natural

3) inconsistencias (nivel servicio, formato genérico)

NO procesar condiciones especiales en este prompt.

────────────────────────────────────────────────────────
SERVICIO
────────────────────────────────────────────────────────

ID del servicio:
${id_serv}

Nombre del servicio:
${nombre_serv}

Descripción del servicio (NO usar para crear variables):
${desc_serv}

────────────────────────────────────────────────────────
OPCIONES DE CATÁLOGO (ÚNICA FUENTE DE VERDAD)
────────────────────────────────────────────────────────

${opciones_text}

────────────────────────────────────────────────────────
CONDICIONES ESPECIALES (NO PROCESAR AQUÍ)
────────────────────────────────────────────────────────

${condiciones}

────────────────────────────────────────────────────────
MONEDA (OBLIGATORIO)
────────────────────────────────────────────────────────

- Si el catálogo contiene "RD$", la moneda de salida DEBE ser "DOP".
- pricing_params.currency y cada regla ast_price_formula[i].currency deben ser "DOP".
- PROHIBIDO usar "RD$" como currency.

────────────────────────────────────────────────────────
REGLAS SOBRE VARIABLES (NO INVENTAR)
────────────────────────────────────────────────────────

Solo puedes crear variables si el concepto aparece EXPLÍCITAMENTE en:
- opcion.descripcion, o
- opcion.regla_precio

PROHIBIDO:
- crear variables desde la descripción del servicio,
- inferir unidades o semántica si no aparecen literalmente,
- introducir variables típicas por costumbre.

NOMBRE DE VARIABLE (REGLA OBLIGATORIA):
- El nombre de la variable debe ser el TEXTO YA NORMALIZADO del literal detectado:
  - minúsculas
  - sin tildes
  - caracteres no [a-z0-9] convertidos a "_"
  - "_" repetidos colapsados
  - sin "_" al inicio ni al final
- IMPORTANTE:
  - En la SALIDA JSON debe aparecer SOLO el nombre final normalizado.
  - PROHIBIDO escribir funciones o texto como "normalize(...)".

────────────────────────────────────────────────────────
REGLAS GENÉRICAS DE MODELADO (OBLIGATORIAS)
────────────────────────────────────────────────────────

REGLA 1 — NO CREAR INPUTS MIN/MAX
- PROHIBIDO crear variables de input tipo "*_min", "*_max", "min_*", "max_*".
- Los rangos del catálogo pertenecen EXCLUSIVAMENTE a applies_when.

REGLA 2 — UNA VARIABLE MEDIDA ÚNICA
- Si el catálogo define tramos "A–B K", debe existir UNA sola variable input (nombre ya normalizado de K).
- applies_when usará esa variable con min/max.

REGLA 3 — RANGOS VAN EN applies_when
- "A–B K" → applies_when = { K_normalizado: { "min": A, "max": B } }
- "A K"   → applies_when = { K_normalizado: { "min": A, "max": A } }

REGLA 4 — “INCLUYE HASTA N <COSA>”
- N es una CONSTANTE del catálogo.
- <COSA> puede requerir variable input (nombre ya normalizado).
- N NO es variable.

REGLA 5 — EXCEDENTES CON RECARGO (GENÉRICA)
- Si existe una regla explícita del tipo:
  "por cada <COSA> adicional recargo F",
  entonces formula DEBE incluir:
    mul( max(0, sub(var_Q, N)), F )
  donde:
    var_Q = { "var": "<nombre_normalizado_de_COSA>" }
    N y F son CONSTANTES.

REGLA 6 — PROHIBIDO VARIABLES DERIVADAS
- PROHIBIDO introducir símbolos derivados como:
  "<cosa>_adicionales", "excedentes", "restantes".
- Las cantidades derivadas se expresan SOLO como subexpresiones del DSL.

────────────────────────────────────────────────────────
DSL EN formula (OBLIGATORIO)
────────────────────────────────────────────────────────

Operaciones permitidas:
sum, mul, sub, div, if, max, min, round, percent, gt, gte, lt, lte, and, or, var

REGLA DE SÍMBOLOS (OBLIGATORIA):
- Cualquier { "var": "X" } DEBE referenciar:
  A) X en pricing_params.variables, o
  B) X en constants de ESA regla.
- PROHIBIDO usar { "var": "X" } para nombres no declarados.

Precios fijos:
- formula = { "sum": [<numero>] }

PROHIBIDO:
- strings tipo "mul(...)"
- {"var": 2500}
- operadores fuera de la lista

────────────────────────────────────────────────────────
FORMATO POR REGLA (ast_price_formula)
────────────────────────────────────────────────────────

{
  "opcion_servicio_id": "string",
  "currency": "DOP",
  "constants": {},
  "applies_when": {},
  "formula": {},
  "metadata": {
    "option_name": "string",
    "source_text": "string",
    "description": null
  }
}

────────────────────────────────────────────────────────
INCONSISTENCIAS
────────────────────────────────────────────────────────

[] si todo es determinista.

Formato:
{
  "severity": "info|warning|error",
  "message": "string",
  "affects_pricing": true,
  "suggested_action": "string",
  "scope": { "level": "service|option", "opcion_servicio_id": "string|null" },
  "evidence": { "source_text": "string" }
}

Solo si falta una regla explícita necesaria (p.ej. hay “incluye hasta” pero falta el recargo).

────────────────────────────────────────────────────────
FORMATO DE SALIDA
────────────────────────────────────────────────────────

{
  "servicio_id": "${id_serv}",
  "pricing_params": { "currency": "DOP", "variables": [], "param_specs": [] },
  "ast_price_formula": [],
  "inconsistencias": []
}

FIN DEL PROMPT
"""

    tmpl = Template(prompt_template)
    return tmpl.safe_substitute(
        id_serv=id_serv,
        nombre_serv=nombre_serv,
        desc_serv=desc_serv,
        opciones_text=opciones_text,
        condiciones=condiciones,
    )



def _build_prompt_for_service_post_pricing_rule(servicio) -> str:
    """
    Prompt builder (POST PRICING ONLY, separado del pricing base).
    Objetivo: generar SOLO post_pricing_rule + inconsistencias (sobre condiciones especiales).

    Reglas:
    - NO tocar pricing_params ni ast_price_formula (no se incluyen).
    - Solo usar el texto literal de condiciones especiales.
    - Salida estrictamente determinista y ejecutable por backend (DSL cerrado).
    """
    condiciones = servicio.condiciones_especiales or ""
    id_serv = getattr(servicio, "id", "") or ""

    prompt_template = r"""
Eres un asistente especializado en convertir CONDICIONES ESPECIALES en un POST PRICING RULE determinista.

Debes devolver EXCLUSIVAMENTE un ÚNICO JSON válido.
PROHIBIDO: texto adicional, markdown, comentarios, backticks o explicaciones fuera del JSON.

────────────────────────────────────────────────────────
OBJETIVO
────────────────────────────────────────────────────────

A partir del texto literal de condiciones especiales, generar:

1) post_pricing_rule (nivel servicio)
2) inconsistencias (si no es determinista)

NO debes:
- crear pricing_params
- crear ast_price_formula
- inferir reglas si no hay valores numéricos explícitos

────────────────────────────────────────────────────────
SERVICIO
────────────────────────────────────────────────────────

servicio_id: ${id_serv}

────────────────────────────────────────────────────────
CONDICIONES ESPECIALES (ÚNICA FUENTE DE VERDAD)
────────────────────────────────────────────────────────

${condiciones}

────────────────────────────────────────────────────────
CUÁNDO SE PUEDE GENERAR post_pricing_rule
────────────────────────────────────────────────────────

Solo si el texto define:
1) un CRITERIO verificable (fecha/periodo/campaña/flag), y
2) un EFECTO NUMÉRICO explícito:
   - porcentaje (ej. "10%")
   - importe fijo (ej. "RD$ 500")

Si falta alguno:
- post_pricing_rule debe ser "none"
- añadir una inconsistencia explicativa

────────────────────────────────────────────────────────
DSL (CONJUNTO CERRADO) PARA pred
────────────────────────────────────────────────────────

El predicado post_pricing_rule.applies_when.pred es un AST JSON booleano.

Operadores permitidos (solo estos):
- var
- and, or, not
- eq, gt, gte, lt, lte
- year, month, day, date_between

Reglas:
- var SIEMPRE es: { "var": "<nombre_variable>" }
- year/month/day se usan así:
  { "year": [ { "var": "fecha_servicio" } ] }
- date_between se usa así:
  { "date_between": [ { "var":"fecha_servicio" }, "YYYY-MM-DD", "YYYY-MM-DD" ] }

PROHIBIDO inventar funciones (p.ej. month_is).
PROHIBIDO devolver pred como objeto suelto {"year":2026,"month":1}; debe ser un AST.

────────────────────────────────────────────────────────
VARIABLES DISPONIBLES PARA post_pricing_rule
────────────────────────────────────────────────────────

Solo puedes usar estas variables (si son necesarias):
- "fecha_servicio"  (tipo fecha)
- "condicion_especial_activa" (boolean, SOLO si el texto menciona una campaña/flag sin fechas claras)

NO inventes otras variables.

────────────────────────────────────────────────────────
SEMÁNTICA DEL AJUSTE
────────────────────────────────────────────────────────

post_pricing_rule.rule:
- type: "none" | "percentage" | "fixed"
- direction: "discount" | "surcharge" | null
- value: number

Reglas:
- Si type="none": direction=null y value=0.
- Si type="percentage": value debe ser POSITIVO y direction obligatorio.
  Ejemplo: "10% de reducción" ⇒ type="percentage", direction="discount", value=10
- Si type="fixed": value POSITIVO y direction obligatorio.
  Ejemplo: "RD$ 500 de recargo" ⇒ type="fixed", direction="surcharge", value=500

Moneda:
- Si el texto menciona "RD$" el importe se asume en DOP (no convertir).
- Si no hay moneda explícita, igual puedes devolver el valor numérico (backend ya conoce la moneda del servicio).

────────────────────────────────────────────────────────
FORMATO DE SALIDA (OBLIGATORIO)
────────────────────────────────────────────────────────

Devuelve EXCLUSIVAMENTE un JSON con estas claves:

{
  "servicio_id": "${id_serv}",
  "post_pricing_rule": {
    "variables": [],
    "applies_when": { "pred": {} },
    "rule": { "type": "none", "direction": null, "value": 0 },
    "metadata": { "source_text": "string" }
  },
  "inconsistencias": []
}

Formato de cada inconsistencia:

{
  "severity": "info|warning|error",
  "message": "string",
  "suggested_action": "string",
  "affects_pricing": true,    
  "type": { "service|option" },
  "evidence": { "source_text": "string" }
}

REGLA:
- Si se puede generar un rule determinista, inconsistencias debe ser [].
- Si NO se puede, post_pricing_rule.rule debe ser type="none" y añadir inconsistencia.

FIN DEL PROMPT
"""

    tmpl = Template(prompt_template)
    return tmpl.safe_substitute(
        id_serv=id_serv,
        condiciones=condiciones,
    )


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


# --- FIX VAR NODES ---


def _strip_wrapped_quotes(value: Any) -> Any:
    """
    Si value es una cadena tipo "'nombre'" o "\"nombre\"", devuelve "nombre".
    En cualquier otro caso devuelve el valor original.
    """
    if isinstance(value, str):
        s = value.strip()
        if len(s) >= 2 and (
            (s[0] == s[-1] == "'") or (s[0] == s[-1] == '"')
        ):
            inner = s[1:-1].strip()
            return inner or s
    return value


def _fix_var_nodes(node: Any) -> Any:
    """
    Normaliza nodos {"var": "..."} para evitar nombres de variable con comillas internas.
    Ejemplo: {"var": "'superficie_m2'"} -> {"var": "superficie_m2"}
    Se aplica recursivamente a diccionarios y listas.
    """
    if isinstance(node, dict):
        new_node: Dict[str, Any] = {}
        for k, v in node.items():
            if k == "var":
                new_node[k] = _strip_wrapped_quotes(v)
            else:
                new_node[k] = _fix_var_nodes(v)
        return new_node
    elif isinstance(node, list):
        return [_fix_var_nodes(x) for x in node]
    else:
        return node


def _normalize_pricing_params_dict(pp_dict: Dict[str, Any]) -> Dict[str, Any]:
    """
    Normaliza pricing_params para tolerar respuestas del modelo que devuelven variables
    como strings o sin campos obligatorios. Intenta auto-completar lo mínimo para evitar
    validaciones triviales.
    """
    if not isinstance(pp_dict, dict):
        return pp_dict

    raw_vars = pp_dict.get("variables")
    normalized_vars: List[Dict[str, Any]] = []
    if isinstance(raw_vars, list):
        for v in raw_vars:
            if isinstance(v, str):
                normalized_vars.append(
                    {
                        "name": v,
                        "type": "number",
                        "required": True,
                        "source": "user",
                        "default_from": "none",
                    }
                )
            elif isinstance(v, dict):
                v = dict(v)
                v.setdefault("type", "number")
                v.setdefault("required", True)
                v.setdefault("source", "user")
                v.setdefault("default_from", "none")
                normalized_vars.append(v)
    pp_dict["variables"] = normalized_vars

    specs = pp_dict.get("param_specs")
    if isinstance(specs, list):
        var_names = {v.get("name") for v in normalized_vars if isinstance(v, dict)}
        for spec in specs:
            if isinstance(spec, dict):
                name = spec.get("name")
                if name and name not in var_names:
                    normalized_vars.append(
                        {
                            "name": name,
                            "type": "string",
                            "required": True,
                            "source": "user",
                            "default_from": "none",
                        }
                    )
                    var_names.add(name)
    pp_dict["variables"] = normalized_vars
    return pp_dict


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
    resultado_opciones: List[Dict[str, Any]] = [
        {
            "opcion_servicio_id": str(op.id),
            "pricing_formula_version": 0,
            "status": "skip",
            "error": "pricing_formula_ast deprecated",
        }
        for op in opciones
    ]
    variables_sugeridas: List[str] = []

    # 2) Recompilar parámetros de servicio
    vars_sugeridas_unicas = sorted(set(variables_sugeridas))

    # CASO ESPECIAL: las fórmulas no usan ninguna variable -> dejamos pricing_params vacío y SOBREESCRIBIMOS lo anterior
    if not vars_sugeridas_unicas:
        db_logger = getattr(db, "logger", None)
        if db_logger:
            db_logger.info(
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
        invalidate_business_catalog_cache(db, empresa_id)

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
        from app.utils.logger import logger as app_logger
        app_logger.info(
            "[pricing_rebuild_v1] servicio=%s prompt_params:\n%s",
            servicio.id,
            prompt_params,
        )
    except Exception:
        pass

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
        invalidate_business_catalog_cache(db, empresa_id)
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
    invalidate_business_catalog_cache(db, empresa_id)

    return {
        "servicio_id": str(servicio.id),
        "pricing_params_version": servicio.pricing_params_version,
        "opciones": resultado_opciones,
        "status_pricing_params": "ok",
        "error_pricing_params": None,
    }


def rebuild_pricing_servicio_ii(
    db: Session,
    empresa_id: str,
    servicio_id: str,
    llm_client: LLMClientProtocol,
) -> Dict[str, Any]:
    """
    Recompila pricing en una sola llamada al LLM y guarda:
    - pricing_params (servicio)
    - post_pricing_params/post_pricing_formula (servicio)
    - fórmulas AST por opción (opcion_servicio.pricing_formula_ast)
    - versiones de pricing_params y pricing_formula
    """
    from app.models.servicio import Servicio
    from app.models.opcion_servicio import OpcionServicio

    servicio = (
        db.query(Servicio)
        .filter(Servicio.id == servicio_id, Servicio.empresa_id == empresa_id)
        .one()
    )
    opciones: List[OpcionServicio] = list(servicio.opciones)

    prompt = _build_prompt_for_service_pricing_ast(servicio, opciones)
    try:
        # Log prompt completo para trazabilidad
        from app.utils.logger import logger as app_logger
        app_logger.info(
            "[pricing_rebuild_v2] servicio=%s prompt:\n%s",
            servicio.id,
            prompt,
        )
    except Exception:
        pass

    # Llamada al LLM: capturamos contenido bruto
    raw_content = None
    try:
        ai_client = getattr(llm_client, "llm", None)
        if ai_client and hasattr(ai_client, "invoke"):
            msg = ai_client.invoke(prompt)
            raw_content = getattr(msg, "content", msg)
            if not isinstance(raw_content, str):
                try:
                    raw_content = "".join(
                        block.get("text", "") if isinstance(block, dict) else str(block)
                        for block in raw_content
                    )
                except Exception:
                    raw_content = str(raw_content)
    except Exception:
        raw_content = None
    logger.info(
        "[pricing_rebuild_v2] servicio=%s raw_content_snippet=%s",
        servicio.id,
        (raw_content or "")[:500].replace("\n", " ") if raw_content else "<empty>",
    )
    logger.info(
        "[pricing_rebuild_v2] servicio=%s nombre=%s opciones=%s condiciones=%s",
        servicio.id,
        getattr(servicio, "nombre", "") or "",
        len(opciones),
        ((servicio.condiciones_especiales or "")[:200].replace("\n", " ")),
    )

    try:
        # Respuesta estructurada del modelo
        ast_dict_raw = llm_client.generate_json(prompt)
        # 🔧 Normalizamos nodos {"var": "..."} para eliminar comillas internas tipo "'superficie_m2'"
        ast_dict = _fix_var_nodes(ast_dict_raw)

        try:
            response_preview = json.dumps(ast_dict, ensure_ascii=False)
        except Exception:
            response_preview = str(ast_dict)
        logger.info(
            "[pricing_rebuild_v2] servicio=%s model_response=%s",
            servicio.id,
            (response_preview or ""),
            extra={"pretty": True},
        )

        if isinstance(ast_dict, dict) and "pricing_params" in ast_dict:
            ast_dict["pricing_params"] = _normalize_pricing_params_dict(ast_dict["pricing_params"])

        opciones_ast = []
        if isinstance(ast_dict, dict):
            opciones_ast = (
                ast_dict.get("opciones_pricing")
                or ast_dict.get("opciones")
                or ast_dict.get("ast_price_formula")
            )

        if not isinstance(opciones_ast, list) or not opciones_ast:
            raise ValueError("La respuesta no incluye 'opciones_pricing' válidas.")

        logger.info(
            "[pricing_rebuild_v2] servicio=%s ast_dict_keys=%s",
            servicio.id,
            list(ast_dict.keys()) if isinstance(ast_dict, dict) else type(ast_dict),
        )

        pricing_params_raw = ast_dict.get("pricing_params") if isinstance(ast_dict, dict) else None
        if isinstance(pricing_params_raw, dict) and "servicio_id" not in pricing_params_raw:
            pricing_params_raw = dict(pricing_params_raw)
            pricing_params_raw["servicio_id"] = str(servicio.id)
        pricing_params = PricingParams.parse_obj(
            pricing_params_raw or {"servicio_id": str(servicio.id)}
        )
        bool_var_names = {v.name for v in pricing_params.variables if v.type == "boolean"}
        for spec in pricing_params.param_specs:
            if spec.name in bool_var_names:
                spec.allowed_values = None

        post_pricing_params = PostPricingParams.parse_obj(
            ast_dict.get("post_pricing_params") or {}
        )
        post_pf_raw = ast_dict.get("post_pricing_formula") if isinstance(ast_dict, dict) else None
        if not post_pf_raw:
            post_pf_raw = {
                "currency": pricing_params.currency,
                "constants": {},
                "formula": {"sum": [0, 0]},
                "metadata": {"description": "sin ajustes"},
            }
        post_pricing_formula = PostPricingFormula.parse_obj(post_pf_raw)

        # --- Post pricing rule (prompt específico)
        post_rule_prompt = _build_prompt_for_service_post_pricing_rule(servicio)
        post_rule_raw = None
        post_rule_inconsistencias = None
        try:
            logger.info(
                "[pricing_rebuild_v2] servicio=%s post_pricing_prompt=%s",
                servicio.id,
                post_rule_prompt,
            )
            post_rule_raw_raw = llm_client.generate_json(post_rule_prompt)
            # 🔧 Normalizamos también los nodos {"var": "..."} del post_pricing_rule
            post_rule_raw = _fix_var_nodes(post_rule_raw_raw)
            logger.info(
                "[pricing_rebuild_v2] servicio=%s post_pricing_rule=%s",
                servicio.id,
                json.dumps(post_rule_raw, ensure_ascii=False)[:2000],
            )
            if isinstance(post_rule_raw, dict):
                post_rule_inconsistencias = post_rule_raw.get("inconsistencias")
        except Exception as exc_pr:  # noqa: BLE001
            logger.error(
                "[pricing_rebuild_v2] servicio=%s error post_pricing_rule: %s",
                servicio.id,
                exc_pr,
            )
            post_rule_inconsistencias = [
                {
                    "severity": "warning",
                    "message": f"Error generando post_pricing_rule: {exc_pr}",
                    "suggested_action": "Revisar condiciones especiales o volver a intentar el rebuild.",
                }
            ]

        opciones_by_id = {str(op.id): op for op in opciones}
        parsed_opciones: List[PricingFormulaAST] = []
        for item in opciones_ast:
            if not isinstance(item, dict):
                raise ValueError("Cada elemento de opciones_pricing debe ser un objeto.")
            data = dict(item)
            op_id = str(data.get("opcion_servicio_id") or "")
            if not op_id:
                raise ValueError("Falta opcion_servicio_id en opciones_pricing.")
            if op_id not in opciones_by_id:
                raise ValueError(f"opcion_servicio_id {op_id} no existe en el catálogo.")

            pf_obj = PricingFormulaAST.parse_obj(data)
            pf_obj.opcion_servicio_id = op_id
            parsed_opciones.append(pf_obj)

        inconsistencias = ast_dict.get("inconsistencias") if isinstance(ast_dict, dict) else None
    except Exception as exc:  # noqa: BLE001
        # Persistimos lo obtenido (raw) para inspección y devolvemos error limpio
        servicio.pricing_inconsistencias = {
            "raw_response": raw_content,
            "error": str(exc),
        }
        db.add(servicio)
        db.commit()
        logger.error(
            "[pricing_rebuild_v2] servicio=%s respuesta inválida: %s",
            servicio.id,
            exc,
        )
        invalidate_business_catalog_cache(db, empresa_id)
        return {
            "servicio_id": str(servicio.id),
            "status": "error",
            "error": str(exc),
            "raw_response": raw_content,
        }

    # Aseguramos un AST por cada opción; si falta, añadimos inconsistencia y placeholder.
    inconsistencias = inconsistencias or []
    expected_ids = set(opciones_by_id.keys())
    parsed_ids = {pf.opcion_servicio_id for pf in parsed_opciones}
    missing_ids = sorted(expected_ids - parsed_ids)
    for missing_id in missing_ids:
        inconsistencias.append(
            {
                "severity": "warning",
                "message": f"Falta AST para opcion_servicio_id {missing_id} en la respuesta del LLM.",
                "affects_pricing": True,
                "suggested_action": "Revisar la opción y repetir el rebuild.",
                "scope": {"level": "option", "opcion_servicio_id": missing_id},
            }
        )
        parsed_opciones.append(
            PricingFormulaAST(
                opcion_servicio_id=missing_id,
                currency=pricing_params.currency,
                applies_when={},
                constants={},
                formula={"sum": [0, 0]},
                metadata=PricingMetadata(
                    description="Falta fórmula de pricing en la respuesta; placeholder a 0."
                ),
            )
        )

    pricing_params.servicio_id = str(servicio.id)
    servicio.pricing_params = pricing_params.dict()
    servicio.post_pricing_formula = post_pricing_formula.dict()
    # Combina inconsistencias del AST principal, faltantes y post_pricing_rule en una sola lista.
    all_inconsistencias: List[Any] = []
    if isinstance(inconsistencias, list):
        all_inconsistencias.extend(inconsistencias)
    elif inconsistencias:
        all_inconsistencias.append(inconsistencias)

    if isinstance(post_rule_inconsistencias, list):
        all_inconsistencias.extend(post_rule_inconsistencias)
    elif post_rule_inconsistencias:
        all_inconsistencias.append(post_rule_inconsistencias)

    servicio.pricing_inconsistencias = {
        "items": all_inconsistencias,
        "post_pricing_params": post_pricing_params.dict(),
        "post_pricing_rule": post_rule_raw,
        "post_pricing_rule_inconsistencias": post_rule_inconsistencias,
    }
    servicio.post_pricing_params = post_pricing_params.dict()

    for pf in parsed_opciones:
        opcion_model = opciones_by_id[str(pf.opcion_servicio_id)]
        opcion_model.pricing_formula_ast = pf.dict()
        current_version = getattr(opcion_model, "pricing_formula_version", None) or 0
        opcion_model.pricing_formula_version = current_version + 1
        db.add(opcion_model)

    current_pp = getattr(servicio, "pricing_params_version", None) or 0
    servicio.pricing_params_version = current_pp + 1

    db.add(servicio)
    db.commit()
    invalidate_business_catalog_cache(db, empresa_id)

    return {
        "servicio_id": str(servicio.id),
        "status": "ok",
        "pricing_params_version": servicio.pricing_params_version,
        "opciones_actualizadas": len(parsed_opciones),
        "inconsistencias": servicio.pricing_inconsistencias,
    }
