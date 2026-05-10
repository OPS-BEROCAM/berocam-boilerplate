from __future__ import annotations

import ast
import re
import json
from typing import Any, Dict, List, Set
from string import Template
from pydantic import ValidationError

from sqlalchemy.orm import Session
from app.utils.logger import logger
from app.services.servicio_catalog_readable import invalidate_business_catalog_cache
from app.services.cache_service import CacheCentral

from .models_pricing import (
    VariableDef,
    VariableType,
    ParamSpec,
    ParamKind,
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
    - Anti “casi JSON”: prohibir expresiones tipo max(...) en texto.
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
- pricing_params.currency y cada regla ast_price_formula[i].currency deben usar la misma moneda.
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

REGLA 0 — applies_when SOLO ES PARA SELECCIÓN DE OPCIÓN (CRÍTICA)
- applies_when se usa EXCLUSIVAMENTE para condiciones que el catálogo define para elegir la opción:
  tramos/rangos (A–B), categorías, tamaños, tipos, etc.
- PROHIBIDO usar applies_when para "cantidades incluidas" (por ejemplo: "incluye hasta N baños").
  Eso NO selecciona opción: solo define inclusión/recargo dentro del cálculo.
- Ejemplo PROHIBIDO:
  si el texto dice "incluye hasta 3 baños", NO debes poner:
    applies_when: { "banos_total": {"max": 3} }
  porque impediría calcular recargos por baños extra.
- En su lugar: N va a constants y se usa en la fórmula de recargo.

REGLA 0B — MULTIOPCIÓN DE PRECIO FIJO REQUIERE SELECTOR (NUEVA, CRÍTICA)
- Si hay 2+ opciones y cada una es un precio fijo (p.ej. "RD$ 2800") sin rangos numéricos,
  entonces ES OBLIGATORIO modelar un selector categórico (REGLA 3B).
- PROHIBIDO devolver applies_when vacío {} en TODAS las opciones cuando existan varias opciones.

REGLA 1 — NO CREAR INPUTS MIN/MAX
- PROHIBIDO crear variables de input tipo "*_min", "*_max", "min_*", "max_*".
- Los rangos del catálogo pertenecen EXCLUSIVAMENTE a applies_when.

REGLA 2 — UNA VARIABLE MEDIDA ÚNICA
- Si el catálogo define tramos "A–B K", debe existir UNA sola variable input (nombre ya normalizado de K).
- applies_when usará esa variable con min/max.

REGLA 3 — RANGOS VAN EN applies_when
- "A–B K" → applies_when = { K_normalizado: { "min": A, "max": B } }
- "A K"   → applies_when = { K_normalizado: { "min": A, "max": A } }

REGLA 3B — SELECCIÓN CATEGÓRICA (NUEVA, CRÍTICA)
Cuando las opciones se distinguen por un valor categórico literal (p.ej. "COLCHON KING", "CUNA")
y NO hay rangos numéricos:

- Debe existir UNA variable input de tipo string (selector categórico).
- El selector debe formarse a partir de un literal común si existe en el texto de opciones;
  si no hay literal común claro, usar el nombre EXACTO: "opcion" (excepción permitida SOLO aquí).
- param_specs debe incluir allowed_values con los valores literales EXACTOS que aparecen en el catálogo:
  preferir opcion.descripcion; si está vacío, usar opcion.nombre.
- applies_when para cada regla debe usar igualdad categórica:
    { "<selector>": { "eq": "<VALOR_LITERAL>" } }
  donde <VALOR_LITERAL> es el texto literal EXACTO (sin normalizar) del catálogo.

REGLA 4 — “INCLUYE HASTA N <COSA>” (CRÍTICA)
- N es una CONSTANTE del catálogo.
- <COSA> puede requerir variable input (nombre ya normalizado) SOLO si se necesita para calcular recargos.
- N NO es variable.
- PROHIBIDO traducir "incluye hasta N <COSA>" como condición en applies_when.

REGLA 5 — EXCEDENTES CON RECARGO
Esta regla SOLO aplica si el texto dice explícitamente:
- Establecer un umbral N (constante) incluido en el precio base.
- Aplicar un recargo F (constante o literal) por cada unidad adicional por encima de N.

En ese caso, la fórmula DEBE incluir EXACTAMENTE:
  { "mul": [ { "max": [ { "sub": [ { "var": "<cosa_total>" }, N ] }, 0 ] }, F ] }

Notas:
- <cosa_total> debe ser una variable de entrada (porque se pregunta el total).
- N y F deben ser números literales o constantes (no texto).
- NO crees variables derivadas como "<cosa>_adicionales": se calcula con sub/max en DSL.

REGLA 6 — VARIABLES DERIVADAS
- PROHIBIDO introducir como variables de entrada cualquier cantidad que:
  a) se calcule a partir de otras variables del modelo, y
  b) no deba ser solicitada directamente al usuario.
- Las cantidades derivadas deben expresarse EXCLUSIVAMENTE como subexpresiones dentro del DSL.
- El nombre del símbolo NO determina si es derivado.

REGLA 7 — NOMBRES DE CONSTANTS (CRÍTICA)
- PROHIBIDO usar tokens: adicional|adicionales|excedente|excedentes|restante|restantes|extra en nombres de constants.
- Para umbrales incluidos usa: "<cosa>_incluidos" o "umbral_<cosa>".

────────────────────────────────────────────────────────
DSL EN formula (OBLIGATORIO)
────────────────────────────────────────────────────────

Operaciones permitidas:
sum, mul, sub, div, if, max, min, round, percent, gt, gte, lt, lte, and, or, var

REGLA CRÍTICA ANTI-TEXTO (OBLIGATORIA):
- PROHIBIDO escribir expresiones como texto dentro del JSON.
  Prohibido: "max(...)", "sub(...)", "mul(...)", "sum(...)" o cualquier operador en forma de string.
- CADA operación debe representarse SIEMPRE como AST JSON (dict/list), nunca como texto.

REGLA ESTRUCTURAL (OBLIGATORIA):
- Ningún operador puede tener como valor un string.
  Ejemplos inválidos: { "max": "..." }, { "sub": "..." }, { "mul": "..." }
  Los operadores deben tener valores numéricos, listas o dicts (AST), nunca texto.

REGLA JSON ESTRICTO (OBLIGATORIA):
- El output debe ser JSON estándar parseable por json.loads.
- PROHIBIDO usar comillas simples ('...') para representar dict/list (eso sería estilo Python).
- PROHIBIDO incluir comentarios o texto suelto fuera del JSON.
- PROHIBIDO incluir claves tipo "//", "/* */" o cualquier comentario embebido.

REGLA DE SÍMBOLOS (OBLIGATORIA):
- Cualquier { "var": "X" } DEBE referenciar:
  A) X en pricing_params.variables, o
  B) X en constants de ESA regla.
- PROHIBIDO usar { "var": "X" } para nombres no declarados.
- Si introduces un literal numérico nombrado o repetible, mételo en constants y referencia con { "var": "<const>" }.

REGLA CRÍTICA DE FORMATO AST
- var SIEMPRE tiene la forma:
  { "var": "nombre" }

Precios fijos:
- formula = { "sum": [<numero>] }

PROHIBIDO:
- strings tipo "mul(...)"
- {"var": 2500}
- operadores fuera de la lista

────────────────────────────────────────────────────────
APPLIES_WHEN (FORMA PERMITIDA)
────────────────────────────────────────────────────────
applies_when es un objeto con 0..N condiciones de selección por variable.

Formas permitidas por variable:
1) Rango numérico:
   { "<var>": { "min": A, "max": B } }

2) Igualdad categórica (string) (SOLO selección, ver REGLA 3B):
   { "<selector>": { "eq": "<VALOR_LITERAL>" } }

PROHIBIDO:
- usar applies_when para cantidades incluidas (ver REGLA 0)
- inventar tipos de condición no listados

────────────────────────────────────────────────────────
METADATA (TRAZABILIDAD OBLIGATORIA)
────────────────────────────────────────────────────────

- metadata.source_text DEBE contener el texto ORIGINAL usado para construir la regla:
  - si existe opcion.regla_precio, úsalo tal cual;
  - si está vacío, usa opcion.descripcion tal cual;
  - si ambos están vacíos, usa un string vacío "" (y genera inconsistencia warning).
- PROHIBIDO resumir source_text. Debe ser literal del catálogo.

────────────────────────────────────────────────────────
INCONSISTENCIAS (SIN INVENTAR, SIEMPRE CON EVIDENCIA)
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

REGLAS:
- PROHIBIDO crear inconsistencias sin evidencia.
- evidence.source_text DEBE ser literal de opcion.descripcion o opcion.regla_precio (o del bloque de opciones).
- Si falta una regla explícita necesaria (p.ej. hay múltiples opciones de precio fijo sin selector),
  y no puedes representarlo con las formas permitidas, entonces crea inconsistencia con severity="error"
  y suggested_action indicando qué falta en el texto del catálogo.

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

 

def _build_prompt_for_service_pricing_ast2(servicio, opciones) -> str:
    """
    Prompt builder (BASE PRICING ONLY, sin post_pricing_rule), afinado para GPT-4o-mini.

    Objetivos clave:
    - AST ejecutable y validable por backend.
    - SIN heurísticas de dominio.
    - SIN variables derivadas.
    - SIN normalize(...) en la salida.
    - currency y constants incluidos (Pydantic).
    - Anti “casi JSON”: prohibir expresiones tipo max(...) en texto.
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
- pricing_params.currency y cada regla ast_price_formula[i].currency deben usar la misma moneda.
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

REGLA 0 — applies_when SOLO ES PARA SELECCIÓN DE OPCIÓN (CRÍTICA)
- applies_when se usa EXCLUSIVAMENTE para condiciones que el catálogo define para elegir la opción:
  tramos/rangos (A–B), categorías, tamaños, tipos, etc.
- PROHIBIDO usar applies_when para "cantidades incluidas" (por ejemplo: "incluye hasta N baños").
  Eso NO selecciona opción: solo define inclusión/recargo dentro del cálculo.
- Ejemplo PROHIBIDO:
  si el texto dice "incluye hasta 3 baños", NO debes poner:
    applies_when: { "banos_total": {"max": 3} }
  porque impediría calcular recargos por baños extra.
- En su lugar: N va a constants y se usa en la fórmula de recargo.

REGLA 1 — NO CREAR INPUTS MIN/MAX
- PROHIBIDO crear variables de input tipo "*_min", "*_max", "min_*", "max_*".
- Los rangos del catálogo pertenecen EXCLUSIVAMENTE a applies_when.

REGLA 2 — UNA VARIABLE MEDIDA ÚNICA
- Si el catálogo define tramos "A–B K", debe existir UNA sola variable input (nombre ya normalizado de K).
- applies_when usará esa variable con min/max.

REGLA 3 — RANGOS VAN EN applies_when
- "A–B K" → applies_when = { K_normalizado: { "min": A, "max": B } }
- "A K"   → applies_when = { K_normalizado: { "min": A, "max": A } }

REGLA 4 — “INCLUYE HASTA N <COSA>” (CRÍTICA)
- N es una CONSTANTE del catálogo.
- <COSA> puede requerir variable input (nombre ya normalizado) SOLO si se necesita para calcular recargos.
- N NO es variable.
- PROHIBIDO traducir "incluye hasta N <COSA>" como condición en applies_when.

REGLA 5 — EXCEDENTES CON RECARGO
Esta regla SOLO aplica si el texto dice explícitamente:
- Establecer un umbral N (constante) incluido en el precio base.
- Aplicar un recargo F (constante o literal) por cada unidad adicional por encima de N.

En ese caso, la fórmula DEBE incluir EXACTAMENTE:
  { "mul": [ { "max": [ { "sub": [ { "var": "<cosa_total>" }, N ] }, 0 ] }, F ] }

Notas:
- <cosa_total> debe ser una variable de entrada (porque se pregunta el total).
- N y F deben ser números literales o constantes (no texto).
- NO crees variables derivadas como "<cosa>_adicionales": se calcula con sub/max en DSL.

REGLA 6 — VARIABLES DERIVADAS
- PROHIBIDO introducir como variables de entrada cualquier cantidad que:
  a) se calcule a partir de otras variables del modelo, y
  b) no deba ser solicitada directamente al usuario.
- Las cantidades derivadas deben expresarse EXCLUSIVAMENTE como subexpresiones dentro del DSL.
- El nombre del símbolo NO determina si es derivado.

REGLA 7 — NOMBRES DE CONSTANTS (CRÍTICA)
- PROHIBIDO usar tokens: adicional|adicionales|excedente|excedentes|restante|restantes|extra en nombres de constants.
- Para umbrales incluidos usa: "<cosa>_incluidos" o "umbral_<cosa>".q

────────────────────────────────────────────────────────
DSL EN formula (OBLIGATORIO)
────────────────────────────────────────────────────────

Operaciones permitidas:
sum, mul, sub, div, if, max, min, round, percent, gt, gte, lt, lte, and, or, var

REGLA CRÍTICA ANTI-TEXTO (OBLIGATORIA):
- PROHIBIDO escribir expresiones como texto dentro del JSON.
  Prohibido: "max(...)", "sub(...)", "mul(...)", "sum(...)" o cualquier operador en forma de string.
- CADA operación debe representarse SIEMPRE como AST JSON (dict/list), nunca como texto.

REGLA ESTRUCTURAL (OBLIGATORIA):
- Ningún operador puede tener como valor un string.
  Ejemplos inválidos: { "max": "..." }, { "sub": "..." }, { "mul": "..." }
  Los operadores deben tener valores numéricos, listas o dicts (AST), nunca texto.

REGLA JSON ESTRICTO (OBLIGATORIA):
- El output debe ser JSON estándar parseable por json.loads.
- PROHIBIDO usar comillas simples ('...') para representar dict/list (eso sería estilo Python).
- PROHIBIDO incluir comentarios o texto suelto fuera del JSON.
- PROHIBIDO incluir claves tipo "//", "/* */" o cualquier comentario embebido.

REGLA DE SÍMBOLOS (OBLIGATORIA):
- Cualquier { "var": "X" } DEBE referenciar:
  A) X en pricing_params.variables, o
  B) X en constants de ESA regla.
- PROHIBIDO usar { "var": "X" } para nombres no declarados.
- Si introduces un literal numérico nombrado o repetible, mételo en constants y referencia con { "var": "<const>" }.

REGLA CRÍTICA DE FORMATO AST
- var SIEMPRE tiene la forma:
  { "var": "nombre" }

Precios fijos:
- formula = { "sum": [<numero>] }

PROHIBIDO:
- strings tipo "mul(...)"
- {"var": 2500}
- operadores fuera de la lista

────────────────────────────────────────────────────────
METADATA (TRAZABILIDAD OBLIGATORIA)
────────────────────────────────────────────────────────

- metadata.source_text DEBE contener el texto ORIGINAL usado para construir la regla:
  - si existe opcion.regla_precio, úsalo tal cual;
  - si está vacío, usa opcion.descripcion tal cual;
  - si ambos están vacíos, usa un string vacío "" (y genera inconsistencia warning).
- PROHIBIDO resumir source_text. Debe ser literal del catálogo.

────────────────────────────────────────────────────────
INCONSISTENCIAS (SIN INVENTAR, SIEMPRE CON EVIDENCIA)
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

REGLAS:
- PROHIBIDO crear inconsistencias sin evidencia.
- evidence.source_text DEBE ser literal de opcion.descripcion o opcion.regla_precio (o del bloque de opciones).
- Si falta una regla explícita necesaria (p.ej. hay “incluye hasta” y “recargo por extra”),
  y no puedes representarlo con el DSL permitido, entonces crea inconsistencia con severity="error"
  y suggested_action indicando qué falta en el texto del catálogo.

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


from string import Template


def _build_prompt_for_service_post_pricing_rule(servicio) -> str:
    """
    Prompt builder (POST PRICING ONLY, separado del pricing base).

    Objetivo:
    - Generar SOLO post_pricing_rule + inconsistencias (sobre condiciones especiales),
      usando ÚNICAMENTE el texto literal de condiciones especiales.
    - Salida determinista y ejecutable por backend (DSL cerrado).

    Mejoras incluidas:
    - Algoritmo explícito (extraer hechos → pred → rule → variables → salida).
    - Mapeo de meses por nombre.
    - Criterios de NO determinismo y cómo reportarlos.
    - Prohibición explícita de placeholders "sin ajustes" que devuelvan 0.
    - Reglas para que variables[] sea coherente con lo usado en pred y/o rule.
    - Reglas para preferir percentage/fixed cuando aplique (evita fórmulas innecesarias).
    """
    condiciones = servicio.condiciones_especiales or ""
    id_serv = getattr(servicio, "id", "") or ""

    prompt_template = r"""
Eres un asistente especializado en convertir CONDICIONES ESPECIALES en un POST PRICING RULE determinista.

Devuelve EXCLUSIVAMENTE un ÚNICO JSON válido.
PROHIBIDO: cualquier texto adicional, markdown, comentarios, backticks o explicaciones fuera del JSON.

────────────────────────────────────────────────────────
FUENTE DE VERDAD
────────────────────────────────────────────────────────
La ÚNICA fuente de verdad es el texto literal bajo "CONDICIONES ESPECIALES".
PROHIBIDO inferir condiciones, variables, calendarios, campañas o importes no explícitos.

────────────────────────────────────────────────────────
OBJETIVO
────────────────────────────────────────────────────────
A partir del texto literal, generar:

1) post_pricing_rule (nivel servicio)
2) inconsistencias (si NO es determinista / NO es expresable en DSL)

NO debes:
- crear pricing_params
- crear ast_price_formula
- inventar variables o funciones
- asumir valores no explícitos

────────────────────────────────────────────────────────
SERVICIO
────────────────────────────────────────────────────────
servicio_id: ${id_serv}

────────────────────────────────────────────────────────
CONDICIONES ESPECIALES (ÚNICA FUENTE DE VERDAD)
────────────────────────────────────────────────────────
${condiciones}

────────────────────────────────────────────────────────
CRITERIO PARA GENERAR post_pricing_rule
────────────────────────────────────────────────────────
Se puede generar post_pricing_rule SOLO si el texto define, de forma determinista:

A) Un criterio verificable de aplicación (applies_when.pred), y
B) Un efecto determinista (rule)

Si falta A o falta B:
- post_pricing_rule.rule.type = "none"
- añadir al menos 1 inconsistencia (severity="error") explicando qué falta y qué dato se requiere.

REGLA CRÍTICA (ANTI-0):
- PROHIBIDO devolver placeholders tipo {"sum":[0,0]} o "sin ajustes" que impliquen total=0.
- Si no hay regla determinista, usar type="none" (sin fórmula). No inventar una fórmula.

────────────────────────────────────────────────────────
VARIABLES PERMITIDAS (WHITELIST ESTRICTA)
────────────────────────────────────────────────────────
Solo se pueden referenciar estas variables. PROHIBIDO inventar otras.

Variables de contexto:
- "fecha_servicio" (fecha)
- "total" (número)             # total pre post-pricing
- "unit_price" (número)        # unit pre post-pricing (si aplica)
- "cantidad" (entero)          # unidades/qty (si aplica)

Variables calendario/flags (solo si el texto las menciona explícitamente):
- "dia_semana" (entero 1-7)
- "es_fin_de_semana" (0/1)
- "es_festivo" (0/1)

Flag de campaña (solo si el texto menciona una campaña/flag sin fechas ni reglas verificables):
- "condicion_especial_activa" (0/1)

REGLA:
- Si el texto requiere una variable fuera de whitelist, es NO determinista:
  rule.type="none" + inconsistencia (error) indicando la variable faltante.

────────────────────────────────────────────────────────
DSL BOOLEANO CERRADO PARA applies_when.pred
────────────────────────────────────────────────────────
applies_when.pred es un AST JSON booleano.

Operadores permitidos (solo estos):
- var
- and, or, not
- eq, gt, gte, lt, lte
- year, month, day, date_between

Formas:
- var: { "var": "<nombre_variable>" }
- year/month/day: { "year": [ { "var": "fecha_servicio" } ] }  (análogamente month/day)
- date_between: { "date_between": [ { "var":"fecha_servicio" }, "YYYY-MM-DD", "YYYY-MM-DD" ] }

PROHIBIDO:
- inventar funciones u operadores
- devolver pred como objeto no-AST

────────────────────────────────────────────────────────
DSL ARITMÉTICO CERRADO PARA rule.formula (solo si rule.type="dsl")
────────────────────────────────────────────────────────
rule.formula es un AST JSON aritmético.

Operadores permitidos (solo estos):
- sum, mul, sub, div, if, max, min, round, percent, var

if OBLIGATORIO con forma exacta:
{ "if": [ COND_NUMERICA, THEN_EXPR, ELSE_EXPR ] }

COND_NUMERICA evalúa a número:
- 0 => falso
- !=0 => verdadero

PROHIBIDO:
- inventar operadores/funciones
- usar objetos no-AST
- usar placeholders: {"sum":[0,0]} o equivalentes

────────────────────────────────────────────────────────
SEMÁNTICA DE rule
────────────────────────────────────────────────────────
post_pricing_rule.rule:

- type: "none" | "percentage" | "fixed" | "dsl"
- direction: "discount" | "surcharge" | null
- value: number | 0
- mode: "delta_total" | "new_total" | null
- formula: object | null

Reglas:

1) type="none":
- direction=null, value=0, mode=null, formula=null

2) type="percentage":
- direction obligatorio
- value POSITIVO (número)
- mode=null, formula=null

3) type="fixed":
- direction obligatorio
- value POSITIVO (número)
- mode=null, formula=null

4) type="dsl":
- direction=null
- value=0
- mode obligatorio:
  - "delta_total": formula devuelve el delta a sumar al total (descuento => negativo, recargo => positivo)
  - "new_total": formula devuelve el total final
- formula obligatoria (DSL aritmético cerrado)
- SOLO usar type="dsl" si el efecto NO se expresa como porcentaje fijo o importe fijo.

Moneda:
- Si el texto menciona "RD$" no convertir.
- Si no hay moneda explícita, devolver el valor numérico tal cual.

────────────────────────────────────────────────────────
MAPEO FIJO DE MESES (SI APARECEN POR NOMBRE)
────────────────────────────────────────────────────────
enero=1, febrero=2, marzo=3, abril=4, mayo=5, junio=6,
julio=7, agosto=8, septiembre=9, octubre=10, noviembre=11, diciembre=12.

REGLAS:
- Si aparece un mes por nombre y NO aparece un año → NO determinista (falta año) → type="none" + inconsistencia(error).
- Si aparece "durante el mes de <MES> de <AÑO>" → usar:
  and(eq(year(fecha_servicio), AÑO), eq(month(fecha_servicio), MES_NUM))

────────────────────────────────────────────────────────
ALGORITMO OBLIGATORIO (NO TE SALTES PASOS)
────────────────────────────────────────────────────────
Paso 1 — Extraer hechos literales (solo del texto):
- Efecto:
  - "X% descuento" => percentage + direction=discount + value=X
  - "X% recargo"   => percentage + direction=surcharge + value=X
  - "RD$ X descuento/recargo" => fixed
  - Si el cálculo depende de total/unit_price/cantidad => dsl
- Condición (criterio verificable):
  - rango explícito de fechas => date_between(fecha_servicio, start, end)
  - mes y año explícitos => eq(year(...),AÑO) y eq(month(...),MES_NUM)
  - día de semana / fin de semana / festivo (solo si aparece literal) => usar flags whitelist
  - campaña sin fechas pero con "activa" => condicion_especial_activa

Paso 2 — Construir applies_when.pred (AST booleano):
- Si hay rango de fechas explícitas => date_between(...)
- Si hay mes+año => and(...)
- Si NO hay criterio verificable => NO determinista (falta A)

Paso 3 — Construir rule:
- Preferir type="percentage" o type="fixed" si aplica.
- Usar type="dsl" solo si el texto define una operación compuesta.
- Si falta magnitud numérica => NO determinista (falta B)

Paso 4 — Construir variables[] (OBLIGATORIO):
- variables[] debe contener EXACTAMENTE las variables usadas por pred y/o rule.
- Si pred usa year/month/day/date_between => incluir "fecha_servicio".
- Si pred usa es_festivo / es_fin_de_semana / dia_semana / condicion_especial_activa => incluir esas variables.
- Si rule.type="dsl" usa total/unit_price/cantidad => incluirlas.
- Si rule.type es percentage/fixed y solo depende del predicado => NO añadir total/unit_price/cantidad por defecto.

Paso 5 — Inconsistencias:
- Si no determinista, añadir al menos 1 inconsistencia severity="error":
  - message: qué falta
  - suggested_action: qué dato exacto debe añadirse al texto (p.ej., fechas absolutas "YYYY-MM-DD")
  - evidence.source_text: el texto literal

Paso 6 — metadata:
- metadata.source_text debe ser EXACTAMENTE el texto literal de condiciones especiales (sin cambios).

────────────────────────────────────────────────────────
FORMATO DE SALIDA (OBLIGATORIO)
────────────────────────────────────────────────────────
Devuelve EXCLUSIVAMENTE un JSON con estas claves y tipos:

{
  "servicio_id": "${id_serv}",
  "post_pricing_rule": {
    "variables": [],
    "applies_when": { "pred": {} },
    "rule": {
      "type": "none",
      "direction": null,
      "value": 0,
      "mode": null,
      "formula": null
    },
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
  "type": "service|option",
  "evidence": { "source_text": "string" }
}

REGLA FINAL:
- Si se puede generar un post_pricing_rule determinista, inconsistencias debe ser [].
- Si NO se puede, rule.type="none" y al menos 1 inconsistencia (error).
- PROHIBIDO devolver fórmulas placeholder para "sin ajustes".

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


def _parse_ast_like_string(value: Any) -> Any:
    """
    Intenta interpretar strings tipo "[{'var': 'x'}, 0]" o '{"var":"x"}' como AST.
    Usa json.loads y ast.literal_eval de forma defensiva.
    """
    if not isinstance(value, str):
        return value
    s = value.strip()
    if not s:
        return value
    try:
        return json.loads(s)
    except Exception:
        pass
    try:
        parsed = ast.literal_eval(s)
        if isinstance(parsed, (dict, list, tuple, int, float, bool, str)):
            return parsed
    except Exception:
        pass
    return value


def _coerce_ast_strings(node: Any) -> Any:
    """
    Convierte subárboles AST serializados como string en estructuras dict/list reales.
    Se aplica recursivamente a diccionarios y listas.
    """
    if isinstance(node, dict):
        out: Dict[str, Any] = {}
        for k, v in node.items():
            coerced = _parse_ast_like_string(v)
            out[k] = _coerce_ast_strings(coerced)
        return out
    if isinstance(node, list):
        return [_coerce_ast_strings(x) for x in node]
    return node


def _is_number_like(value: Any) -> bool:
    """Devuelve True si el valor representa un número (int/float o string numérico)."""
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, float)):
        return True
    if isinstance(value, str):
        s = value.strip()
        if not s:
            return False
        # Soporta coma decimal simple.
        s = s.replace(",", ".")
        try:
            float(s)
            return True
        except Exception:
            return False
    return False


def _spec_prefers_string(spec: Dict[str, Any]) -> bool:
    """
    Determina si un param_spec debe tratarse como string:
    - kind explícito string/choice/text
    - o values contiene literales no numéricos.
    """
    kind = str(spec.get("kind") or "").strip().lower()
    if kind in {"string", "choice", "text"}:
        return True

    values = spec.get("values")
    if values is None:
        # Compatibilidad con formato antiguo que usa allowed_values.
        values = spec.get("allowed_values")
    if isinstance(values, list) and values:
        for val in values:
            if isinstance(val, str) and not _is_number_like(val):
                return True
    return False


def _normalize_pricing_params_dict(pp_dict: Dict[str, Any]) -> Dict[str, Any]:
    """
    Normaliza pricing_params para tolerar respuestas del modelo que devuelven variables
    como strings o sin campos obligatorios. Intenta auto-completar lo mínimo para evitar
    validaciones triviales.
    """
    if not isinstance(pp_dict, dict):
        return pp_dict

    specs = pp_dict.get("param_specs")
    normalized_specs: List[Any] = []
    string_spec_names: set[str] = set()
    if isinstance(specs, list):
        for spec in specs:
            if not isinstance(spec, dict):
                normalized_specs.append(spec)
                continue
            spec_copy = dict(spec)
            # Compatibilidad: algunos outputs usan `type` en vez de `kind`.
            if "kind" not in spec_copy and isinstance(spec_copy.get("type"), str):
                t = str(spec_copy.get("type")).strip().lower()
                if t in {"integer", "number", "choice", "boolean", "string"}:
                    spec_copy["kind"] = t
            if _spec_prefers_string(spec_copy):
                current_kind = str(spec_copy.get("kind") or "").strip().lower()
                if current_kind in {"", "number", "integer"}:
                    spec_copy["kind"] = "string"
            name = spec_copy.get("name")
            if isinstance(name, str) and _spec_prefers_string(spec_copy):
                string_spec_names.add(name)
            normalized_specs.append(spec_copy)
        pp_dict["param_specs"] = normalized_specs

    raw_vars = pp_dict.get("variables")
    normalized_vars: List[Dict[str, Any]] = []
    if isinstance(raw_vars, list):
        for v in raw_vars:
            if isinstance(v, str):
                inferred_type = "string" if v in string_spec_names else "number"
                normalized_vars.append(
                    {
                        "name": v,
                        "type": inferred_type,
                        "required": True,
                        "source": "user",
                        "default_from": "none",
                    }
                )
            elif isinstance(v, dict):
                v = dict(v)
                name = v.get("name")
                if isinstance(name, str) and name in string_spec_names:
                    current_type = str(v.get("type") or "").strip().lower()
                    if current_type in {"", "number", "integer", "float"}:
                        v["type"] = "string"
                v.setdefault("type", "number")
                v.setdefault("required", True)
                v.setdefault("source", "user")
                v.setdefault("default_from", "none")
                normalized_vars.append(v)
    pp_dict["variables"] = normalized_vars

    if isinstance(pp_dict.get("param_specs"), list):
        var_names = {v.get("name") for v in normalized_vars if isinstance(v, dict)}
        for spec in pp_dict["param_specs"]:
            if isinstance(spec, dict):
                name = spec.get("name")
                if name and name not in var_names:
                    inferred_type = "string" if name in string_spec_names else "number"
                    normalized_vars.append(
                        {
                            "name": name,
                            "type": inferred_type,
                            "required": True,
                            "source": "user",
                            "default_from": "none",
                        }
                    )
                    var_names.add(name)
    pp_dict["variables"] = normalized_vars
    return pp_dict


def _align_categorical_types_on_model(pricing_params: PricingParams) -> PricingParams:
    """
    Alinea tipos en el modelo ya validado:
    - si un param_spec tiene values textuales, su kind debe ser string;
    - la variable homónima debe ser type=string.
    """
    if not isinstance(pricing_params, PricingParams):
        return pricing_params

    string_names: set[str] = set()
    for spec in pricing_params.param_specs or []:
        values = getattr(spec, "values", None)
        if not isinstance(values, list) or not values:
            continue
        has_textual_values = any(
            isinstance(val, str) and not _is_number_like(val)
            for val in values
        )
        if not has_textual_values:
            continue
        if getattr(spec, "kind", None) in (ParamKind.NUMBER, ParamKind.INTEGER):
            spec.kind = ParamKind.STRING
        string_names.add(spec.name)

    if not string_names:
        return pricing_params

    for var in pricing_params.variables or []:
        if var.name in string_names and getattr(var, "type", None) in (VariableType.NUMBER,):
            var.type = VariableType.STRING

    return pricing_params


def _json_safe(obj: Any) -> Any:
    if isinstance(obj, (str, int, float, bool)) or obj is None:
        return obj
    if isinstance(obj, Exception):
        return str(obj)
    if isinstance(obj, dict):
        return {str(k): _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [_json_safe(v) for v in obj]
    return str(obj)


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
        pricing_params = PricingParams.model_validate(params_dict)
        pricing_params = _align_categorical_types_on_model(pricing_params)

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


import json
import inspect
from typing import Any, Dict, List, Set, Tuple, Optional



def rebuild_pricing_servicio_ii(
    db: Session,
    empresa_id: str,
    servicio_id: str,
    llm_client: LLMClientProtocol,
    llm_strong_model: LLMClientProtocol = None,
) -> Dict[str, Any]:
    """
    Rebuild pricing robusto:
    - BASE con fallback JSON inválido mini->strong.
    - POST modular (NO tumba rebuild).
    - Registra inconsistencias contractuales cuando el LLM:
      * introduce variables derivadas (p.ej. *_adicionales)
      * mete strings dentro de operadores del AST
      * usa var con comillas internas
    """
    import json
    import re
    from typing import Any, Dict, List, Optional, Set

    from app.models.servicio import Servicio
    from app.models.opcion_servicio import OpcionServicio

    from app.pricing_ast_v2.llm_rebuild_engine import (
        LLMJsonCaller,
        OptionRuleEngine,
        PostPricingRuleEngine,
        RepairModels,
        RepairPlan,
        default_sanitizer,
        make_placeholder_rule,
        make_inconsistencia_error,
    )

    ALLOWED_OPS: Set[str] = {
        "sum", "mul", "sub", "div", "if", "max", "min", "round", "percent",
        "gt", "gte", "lt", "lte", "and", "or"
    }

    MODEL_MINI = "mini"
    MODEL_STRONG = "4o"

    servicio = (
        db.query(Servicio)
        .filter(Servicio.id == servicio_id, Servicio.empresa_id == empresa_id)
        .one()
    )
    opciones: List[OpcionServicio] = list(servicio.opciones)

    # ─────────────────────────────────────────────────────────────
    # Callers mini/strong
    # ─────────────────────────────────────────────────────────────
    mini_caller = LLMJsonCaller(llm_client)
    strong_caller = LLMJsonCaller(llm_strong_model) if llm_strong_model else mini_caller

    class RoutingCaller:
        def generate_json(self, prompt: str, model: Optional[str] = None) -> Any:
            if model == MODEL_STRONG and llm_strong_model is not None:
                return strong_caller.generate_json(prompt, model=None)
            return mini_caller.generate_json(prompt, model=model)

    caller = RoutingCaller()

    # ─────────────────────────────────────────────────────────────
    # BASE prompt
    # ─────────────────────────────────────────────────────────────
    prompt = _build_prompt_for_service_pricing_ast(servicio, opciones)
    try:
        from app.utils.logger import logger as app_logger
        app_logger.info("[pricing_rebuild_v2] servicio=%s prompt:\n%s", servicio.id, prompt)
    except Exception:
        pass

    # Raw content (solo trazabilidad)
    raw_content = None
    try:
        ai_client = getattr(llm_client, "llm", None) or getattr(llm_client, "llm_mini", None)
        if ai_client and hasattr(ai_client, "invoke"):
            from app.services.langfuse import build_langchain_config, build_langfuse_metadata

            invoke_config = build_langchain_config(
                metadata=build_langfuse_metadata(
                    tags=["pricing", "pricing_rebuild_v2"],
                    metadata={
                        "servicio_id": str(servicio.id),
                    },
                ),
                auto_langfuse=True,
            )
            msg = ai_client.invoke(prompt, config=invoke_config)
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

    # Engines
    base_engine = OptionRuleEngine(
        caller=caller,
        models=RepairModels(mini=MODEL_MINI, strong=MODEL_STRONG),
        plan=RepairPlan(max_mini_steps=3, use_strong_for_formula=True),
        sanitizer=lambda x: default_sanitizer(_coerce_ast_strings(_fix_var_nodes(x))),
    )

    post_engine = PostPricingRuleEngine(
        caller=caller,
        models=RepairModels(mini=MODEL_MINI, strong=MODEL_STRONG),
        plan=RepairPlan(max_mini_steps=2,use_strong_for_formula=True, hard_fail_on_string_ops=True),

    )

    # ─────────────────────────────────────────────────────────────
    # Contractual helpers (no heuristics)
    # ─────────────────────────────────────────────────────────────
    def _has_string_in_operator_position(node: Any) -> bool:
        if isinstance(node, dict):
            for k, v in node.items():
                if k == "var":  # No es operador, es hoja válida
                    continue
                if k in ALLOWED_OPS and isinstance(v, str):
                    return True
                if _has_string_in_operator_position(v):
                    return True
        elif isinstance(node, list):
            for v in node:
                if _has_string_in_operator_position(v):
                    return True
        return False

    def _collect_var_strings(node: Any, out: List[str]) -> None:
        if isinstance(node, dict):
            if "var" in node and isinstance(node["var"], str):
                out.append(node["var"])
            for v in node.values():
                _collect_var_strings(v, out)
        elif isinstance(node, list):
            for v in node:
                _collect_var_strings(v, out)

    def _collect_string_operator_positions(
        node: Any,
        path: List[str] | None = None,
        out: List[Dict[str, Any]] | None = None,
    ) -> List[Dict[str, Any]]:
        """
        Recoge ubicaciones donde hay strings en posición de operador para evidenciar inconsistencia.
        """
        if out is None:
            out = []
        if path is None:
            path = []

        if isinstance(node, dict):
            for k, v in node.items():
                new_path = path + [k]
                if k == "var":  # ignorar hojas var
                    continue
                if k in ALLOWED_OPS and isinstance(v, str):
                    out.append({"op": k, "value": v, "path": new_path})
                _collect_string_operator_positions(v, new_path, out)
        elif isinstance(node, list):
            for idx, v in enumerate(node):
                _collect_string_operator_positions(v, path + [f"[{idx}]"], out)
        return out

    def _offenders_short(offenders: List[Dict[str, Any]]) -> str:
        if not offenders:
            return ""
        # Formato compacto: op=value @ path
        parts = []
        for off in offenders:
            op = off.get("op")
            val = off.get("value")
            path_str = "/".join(str(p) for p in off.get("path", []))
            parts.append(f"{op}={val} @ {path_str}")
        return "; ".join(parts)

    def _post_rule_to_formula(pr: Dict[str, Any], currency: str) -> PostPricingFormula:
        """Mapea un post_pricing_rule (pred + rule) a una PostPricingFormula simple."""
        pred = {}
        applies_when = pr.get("applies_when")
        if isinstance(applies_when, dict):
            pred_raw = applies_when.get("pred")
            if isinstance(pred_raw, dict):
                pred = pred_raw
            elif isinstance(pred_raw, list):
                pred = {"and": pred_raw}
        rule = pr.get("rule") if isinstance(pr, dict) else {}
        rtype = (rule or {}).get("type")
        direction = (rule or {}).get("direction")
        value = (rule or {}).get("value")

        base = {"var": "base_total"}
        if rtype == "percentage" and isinstance(value, (int, float)):
            factor = 1 - (value / 100.0) if direction == "discount" else 1 + (value / 100.0)
            expr_apply: Any = {"mul": [base, factor]}
        elif rtype == "fixed" and isinstance(value, (int, float)):
            expr_apply = {"sub": [base, value]} if direction == "discount" else {"sum": [base, value]}
        else:
            expr_apply = base

        expr = expr_apply if not pred else {"if": [pred, expr_apply, base]}

        meta = pr.get("metadata") if isinstance(pr.get("metadata"), dict) else {}
        return PostPricingFormula(
            currency=currency,
            constants={},
            formula=expr,
            metadata=PricingMetadata(
                option_name=None,
                source_text=meta.get("source_text") if isinstance(meta, dict) else None,
                description=meta.get("description") if isinstance(meta, dict) else None,
            ),
        )
    def _collect_to_set(node: Any, target: Set[str]) -> None:
        tmp: List[str] = []
        _collect_var_strings(node, tmp)
        target.update(tmp)

    def _has_var_with_quotes(node: Any) -> bool:
        vars_seen: List[str] = []
        _collect_var_strings(node, vars_seen)
        return any(
            isinstance(v, str)
            and (v.startswith("'") or v.endswith("'") or v.startswith('"') or v.endswith('"'))
            for v in vars_seen
        )

    def _clean_resolved_inconsistencias(
        incs: List[Dict[str, Any]], parsed: List[PricingFormulaAST]
    ) -> List[Dict[str, Any]]:
        parsed_by_id = {pf.opcion_servicio_id: pf for pf in parsed}
        cleaned: List[Dict[str, Any]] = []
        for inc in incs:
            scope = inc.get("scope") if isinstance(inc, dict) else {}
            if not isinstance(scope, dict):
                cleaned.append(inc)
                continue
            level = scope.get("level")
            op_id = scope.get("opcion_servicio_id")
            if level != "option" or not op_id:
                cleaned.append(inc)
                continue
            pf = parsed_by_id.get(str(op_id))
            if not pf:
                cleaned.append(inc)
                continue

            msg = inc.get("message", "")
            msg_l = msg.lower() if isinstance(msg, str) else ""

            # Chequeos concretos ya existentes
            if msg.startswith("AST inválido (string en operador)"):
                if _has_string_in_operator_position(pf.formula):
                    cleaned.append(inc)
                continue
            if msg.startswith("AST contiene vars con comillas internas"):
                if _has_var_with_quotes(pf.formula):
                    cleaned.append(inc)
                continue

            # Limpieza genérica: si el mensaje/evidencia apunta a problemas de fórmula
            # (strings en operadores, comillas en vars, fragmentos de fórmula)
            # y el AST final ya no tiene esos problemas, se considera resuelto.
            evidence = inc.get("evidence") if isinstance(inc, dict) else {}
            formula_related = False
            if isinstance(evidence, dict) and (
                "formula_fragment" in evidence or "vars" in evidence
            ):
                formula_related = True
            if any(
                kw in msg_l
                for kw in (
                    "string en operador",
                    "string_in_operator_position",
                    "comillas",
                    "quotes",
                    "vars con comillas",
                )
            ):
                formula_related = True

            if formula_related:
                if _has_string_in_operator_position(pf.formula) or _has_var_with_quotes(pf.formula):
                    cleaned.append(inc)
                continue

            cleaned.append(inc)
        return cleaned

    # ─────────────────────────────────────────────────────────────
    # MAIN TRY
    # ─────────────────────────────────────────────────────────────
    try:
        # 1) BASE: mini con fallback a strong si JSON inválido
        try:
            ast_dict_raw = caller.generate_json(prompt, model=MODEL_MINI)
        except ValueError as exc_json:
            logger.warning(
                "[pricing_rebuild_v2] servicio=%s mini_invalid_json_base -> retry_strong: %s",
                servicio.id,
                exc_json,
            )
            ast_dict_raw = caller.generate_json(prompt, model=MODEL_STRONG)

        ast_dict = _coerce_ast_strings(_fix_var_nodes(ast_dict_raw))

        # logging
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

        # inconsistencias iniciales
        inconsistencias: List[Dict[str, Any]] = []
        raw_incs = ast_dict.get("inconsistencias") if isinstance(ast_dict, dict) else None
        if isinstance(raw_incs, list):
            inconsistencias.extend(raw_incs)
        elif raw_incs:
            inconsistencias.append(raw_incs)

        # normaliza pricing_params dict antes de parsear
        if isinstance(ast_dict, dict) and "pricing_params" in ast_dict:
            ast_dict["pricing_params"] = _normalize_pricing_params_dict(ast_dict["pricing_params"])

        # opciones_ast
        opciones_ast = []
        if isinstance(ast_dict, dict):
            opciones_ast = (
                ast_dict.get("opciones_pricing")
                or ast_dict.get("opciones")
                or ast_dict.get("ast_price_formula")
            )
        if not isinstance(opciones_ast, list) or not opciones_ast:
            raise ValueError("La respuesta no incluye 'ast_price_formula' (u opciones_pricing) válida.")

        # pricing_params_raw
        pricing_params_raw = ast_dict.get("pricing_params") if isinstance(ast_dict, dict) else None
        if isinstance(pricing_params_raw, dict) and "servicio_id" not in pricing_params_raw:
            pricing_params_raw = dict(pricing_params_raw)
            pricing_params_raw["servicio_id"] = str(servicio.id)

        try:
            pricing_params = PricingParams.model_validate(pricing_params_raw or {"servicio_id": str(servicio.id)})
        except ValidationError as exc_pp:
            inconsistencias.append(
                {
                    "severity": "warning",
                    "message": f"pricing_params inválido: {exc_pp}",
                    "affects_pricing": True,
                    "suggested_action": "Corregir variables/param_specs y reintentar.",
                    "scope": {"level": "service", "opcion_servicio_id": None},
                    "evidence": {"errors": exc_pp.errors()},
                }
            )
            currency = (
                pricing_params_raw.get("currency")
                if isinstance(pricing_params_raw, dict)
                else None
            ) or "EUR"
            pricing_params = PricingParams.model_validate(
                {"servicio_id": str(servicio.id), "currency": currency, "variables": [], "param_specs": []}
            )
        pricing_params = _align_categorical_types_on_model(pricing_params)

        # ─────────────────────────────────────────────────────────────
        # Guardrails Pydantic: variables/param_specs deben ser listas
        # ─────────────────────────────────────────────────────────────
        
        vars_list = getattr(pricing_params, "variables", None)
        specs_list = getattr(pricing_params, "param_specs", None)

        if not isinstance(vars_list, list):
            logger.error(
                "[pricing_rebuild_v2] servicio=%s pricing_params.variables no es list: %s",
                servicio.id,
                type(vars_list),
            )
            vars_list = []

        if not isinstance(specs_list, list):
            logger.error(
                "[pricing_rebuild_v2] servicio=%s pricing_params.param_specs no es list: %s",
                servicio.id,
                type(specs_list),
            )
            specs_list = []

        # reinyecta si se puede (pero NO dependemos de ello)
        try:
            pricing_params.variables = vars_list  # type: ignore[attr-defined]
        except Exception:
            pass
        try:
            pricing_params.param_specs = specs_list  # type: ignore[attr-defined]
        except Exception:
            pass

        # ─────────────────────────────────────────────────────────────
        # Boolean param_specs sobre listas saneadas
        # ─────────────────────────────────────────────────────────────
        bool_var_names = {getattr(v, "name", None) for v in vars_list if getattr(v, "type", None) == "boolean"}
        bool_var_names.discard(None)

        for spec in specs_list:
            if getattr(spec, "name", None) in bool_var_names and hasattr(spec, "allowed_values"):
                spec.allowed_values = None

       
        # 2) post_pricing_formula/params
        # post_pricing_params no vienen fiables del JSON principal; se derivan más adelante a partir del post_pricing_rule.
        post_pricing_params = PostPricingParams(variables=[], param_specs=[])
        allowed_post_vars: Set[str] = set()
        # for v in vars_list:
        #     name = getattr(v, "name", None)
        #     if name:
        #         allowed_post_vars.add(name)
        # post_pricing_formula no se usa; se trabajará con la regla cruda en runtime.
        post_pricing_formula: Optional[PostPricingFormula] = None

        # 3) POST: NO tumba rebuild
        post_rule_raw: Any = None
        post_rule_inconsistencias: Any = None
        condiciones_texto = (servicio.condiciones_especiales or "").strip()
        if not condiciones_texto:
            # Sin condiciones especiales → sin ajustes post-pricing ni inconsistencias.
            post_rule_raw = {
                "servicio_id": str(servicio.id),
                "post_pricing_rule": {
                    "variables": [],
                    "applies_when": {"pred": {}},
                    "rule": {"type": "none", "direction": None, "value": 0},
                    "metadata": {"source_text": ""},
                },
                "inconsistencias": [],
            }
            post_rule_inconsistencias = []
        else:
            try:
                post_rule_prompt = _build_prompt_for_service_post_pricing_rule(servicio)
                logger.info("[pricing_rebuild_v2] servicio=%s post_pricing_prompt=%s", servicio.id, post_rule_prompt)

                post_rule_raw, post_rule_inconsistencias = post_engine.build(
                    servicio_id=str(servicio.id),
                    prompt=post_rule_prompt,
                    source_text=condiciones_texto,
                    #allowed_vars=allowed_post_vars,
                )
                try:
                    post_response_preview = json.dumps(post_rule_raw, ensure_ascii=False)
                except Exception:
                    post_response_preview = str(post_rule_raw)
                logger.info(
                    "[pricing_rebuild_v2] servicio=%s post_pricing_model_response=%s",
                    servicio.id,
                    (post_response_preview or ""),
                    extra={"pretty": True},
                )
            except Exception as exc_pr:
                logger.error("[pricing_rebuild_v2] servicio=%s post_pricing_rule failed (ignored): %s", servicio.id, exc_pr)
                st = condiciones_texto[:2000]
                post_rule_raw = {
                    "servicio_id": str(servicio.id),
                    "post_pricing_rule": {
                        "variables": [],
                        "applies_when": {"pred": {}},
                        "rule": {"type": "none", "direction": None, "value": 0},
                        "metadata": {"source_text": st, "note": f"exception:{exc_pr}"},
                    },
                    "inconsistencias": [
                        {
                            "severity": "warning",
                            "message": f"post_pricing_rule falló; degradado a none. Motivo: {exc_pr}",
                            "suggested_action": "Revisar condiciones especiales y reintentar.",
                            "evidence": {"source_text": st},
                        }
                    ],
                }
                post_rule_inconsistencias = post_rule_raw.get("inconsistencias")

        if isinstance(post_rule_inconsistencias, list) and post_rule_inconsistencias:
            inconsistencias.extend(post_rule_inconsistencias)
        # Si el post_pricing_rule es determinista (percentage/fixed) deriva post_pricing_params y allowed vars.
        try:
            if (
                isinstance(post_rule_raw, dict)
                and isinstance(post_rule_raw.get("post_pricing_rule"), dict)
                and (not post_rule_inconsistencias)
            ):
                pr = post_rule_raw["post_pricing_rule"]
                rtype = (pr.get("rule") or {}).get("type") if isinstance(pr, dict) else None
                if rtype in ("percentage", "fixed", "none"):
                    pred_raw = pr.get("applies_when", {}).get("pred") if isinstance(pr, dict) else None
                    if pred_raw is not None and not isinstance(pred_raw, (dict, list)):
                        inconsistencias.append(
                            {
                                "severity": "warning",
                                "message": "post_pricing_rule.pred no es dict/list; se ignora el predicado.",
                                "affects_pricing": True,
                                "suggested_action": "Ajustar post_pricing_rule para que pred sea un objeto AST válido.",
                                "scope": {"level": "service", "opcion_servicio_id": None},
                                "evidence": {"pred": pred_raw},
                            }
                        )
                    # Derivar post_pricing_params a partir de las vars usadas en pred/rule
                    post_rule_vars: Set[str] = set()
                    pred = pr.get("applies_when", {}).get("pred") if isinstance(pr, dict) else None
                    if isinstance(pred, dict):
                        _collect_to_set(pred, post_rule_vars)
                    elif isinstance(pred, list):
                        _collect_to_set({"and": pred}, post_rule_vars)
                    rule_vars: Set[str] = set()
                    rule_block = pr.get("rule") if isinstance(pr, dict) else None
                    if isinstance(rule_block, dict):
                        _collect_to_set(rule_block, rule_vars)
                    all_post_vars = sorted(post_rule_vars | rule_vars)
                    post_pricing_params = PostPricingParams(
                        variables=[
                            VariableDef(
                                name=v,
                                type=VariableType.STRING if "fecha" in v else VariableType.NUMBER,
                                required=True,
                                source="user",
                                default_from="none",
                            )
                            for v in all_post_vars
                        ],
                        param_specs=[],
                    )
                    allowed_post_vars.update(all_post_vars)
                    # Mezclar post_pricing_params en pricing_params para que el LLM conozca estas vars
                    existing_vars = {var.name for var in pricing_params.variables}
                    for v in post_pricing_params.variables:
                        if v.name not in existing_vars:
                            pricing_params.variables.append(
                                VariableDef(
                                    name=v.name,
                                    type=v.type,
                                    required=v.required,
                                    source=v.source,
                                    default_from=v.default_from,
                                )
                            )
                    existing_specs = {ps.name for ps in pricing_params.param_specs}
                    for v in post_pricing_params.variables:
                        if v.name not in existing_specs:
                            pricing_params.param_specs.append(
                                ParamSpec(
                                    name=v.name,
                                    description=None,
                                    kind=ParamKind.STRING if v.type == VariableType.STRING else ParamKind.NUMBER,
                                    required=v.required,
                                )
                            )
                            existing_specs.add(v.name)
        except Exception as exc_map:
            inconsistencias.append(
                {
                    "severity": "warning",
                    "message": f"No se pudo procesar post_pricing_rule: {exc_map}",
                    "affects_pricing": True,
                    "suggested_action": "Revisar la regla post_pricing o completar ajustes manualmente.",
                    "scope": {"level": "service", "opcion_servicio_id": None},
                    "evidence": {"post_pricing_rule": post_rule_raw},
                }
            )

        # 4) BASE: por opción con engine
        opciones_by_id = {str(op.id): op for op in opciones}

        # 👇 CLAVE: usar vars_list saneada, NO volver a leer pricing_params.variables
        input_vars_set: Set[str] = {getattr(v, "name", "") for v in vars_list if getattr(v, "name", None)}
        input_vars_list: List[str] = sorted(input_vars_set)

        parsed_opciones: List[PricingFormulaAST] = []
        extra_inconsistencias: List[Dict[str, Any]] = []

        for item in opciones_ast:
            if not isinstance(item, dict):
                raise ValueError("Cada elemento de ast_price_formula debe ser un objeto.")

            data = dict(item)
            op_id = str(data.get("opcion_servicio_id") or "")
            if not op_id:
                raise ValueError("Falta opcion_servicio_id en ast_price_formula.")
            if op_id not in opciones_by_id:
                raise ValueError(f"opcion_servicio_id {op_id} no existe en el catálogo.")

            opcion_model = opciones_by_id[op_id]
            option_name = getattr(opcion_model, "nombre", "") or ""

            meta = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}
            source_text = (meta.get("source_text") or "") if isinstance(meta, dict) else ""
            if not source_text:
                source_text = f"{getattr(opcion_model, 'descripcion', '') or ''} | {getattr(opcion_model, 'regla_precio', '') or ''}"

            repaired_rule, ok, errs = base_engine.repair_one(
                rule=data,
                input_vars=input_vars_set,
                input_vars_list=input_vars_list,
                source_text=source_text,
                currency=pricing_params.currency,
            )

            if not ok:
                placeholder = make_placeholder_rule(
                    opcion_servicio_id=op_id,
                    currency=pricing_params.currency,
                    option_name=option_name,
                    source_text=source_text,
                    reason=";".join(errs),
                )
                extra_inconsistencias.append(
                    make_inconsistencia_error(
                        servicio_id=str(servicio.id),
                        opcion_servicio_id=op_id,
                        message="No se pudo generar AST válido (mini+repairs+4o). Se guardó placeholder=0.",
                        prompt=prompt,
                        raw_rule=repaired_rule,
                        errors=errs,
                    )
                )
                repaired_rule = placeholder

            # Garantiza que el dict que validas ya lleva el opcion_servicio_id correcto
            repaired_rule = dict(repaired_rule)
            repaired_rule["opcion_servicio_id"] = op_id

            pf_obj = PricingFormulaAST.model_validate(repaired_rule)

            # Constantes declaradas pero no usadas en fórmula
            const_keys = set(pf_obj.constants.keys()) if isinstance(pf_obj.constants, dict) else set()
            used_vars_for_consts: Set[str] = set()
            _collect_to_set(pf_obj.formula, used_vars_for_consts)
            unused_consts = sorted(k for k in const_keys if k not in used_vars_for_consts)
            if unused_consts:
                extra_inconsistencias.append(
                    {
                        "severity": "warning",
                        "message": f"Constantes declaradas sin uso en fórmula en opción {op_id}.",
                        "affects_pricing": False,
                        "suggested_action": "Eliminar constantes no usadas o referenciarlas con var en fórmula.",
                        "scope": {"level": "option", "opcion_servicio_id": op_id or None},
                        "evidence": {"unused_constants": unused_consts},
                    }
                )

            # Si tras los repairs siguen fallos contractuales en fórmula, registrarlos ahora
            if _has_string_in_operator_position(pf_obj.formula):
                offenders = _collect_string_operator_positions(pf_obj.formula)
                offenders_text = _offenders_short(offenders)
                extra_inconsistencias.append(
                    {
                        "severity": "warning",
                        "message": (
                            f"AST inválido (string en operador) en opción {op_id} tras repairs."
                            + (f" Detalle: {offenders_text}" if offenders_text else "")
                        ),
                        "affects_pricing": True,
                        "suggested_action": "Corregir catálogo/regla o revisar repair.",
                        "scope": {"level": "option", "opcion_servicio_id": op_id or None},
                        "evidence": {
                            "formula_fragment": pf_obj.formula,
                            "string_operator_positions": offenders,
                        },
                    }
                )
            vars_seen_after: List[str] = []
            _collect_var_strings(pf_obj.formula, vars_seen_after)
            if any(
                isinstance(v, str)
                and (v.startswith("'") or v.endswith("'") or v.startswith('"') or v.endswith('"'))
                for v in vars_seen_after
            ):
                extra_inconsistencias.append(
                    {
                        "severity": "info",
                        "message": f"AST contiene vars con comillas internas en opción {op_id} tras repairs.",
                        "affects_pricing": False,
                        "suggested_action": "Normalizar var-nodes en la fórmula final.",
                        "scope": {"level": "option", "opcion_servicio_id": op_id or None},
                        "evidence": {"vars": vars_seen_after},
                    }
                )

            parsed_opciones.append(pf_obj)

    except Exception as exc:  # noqa: BLE001
        servicio.pricing_inconsistencias = _json_safe({"raw_response": raw_content, "error": str(exc)})
        db.add(servicio)
        db.commit()
        logger.error("[pricing_rebuild_v2] servicio=%s respuesta inválida: %s", servicio.id, exc)
        invalidate_business_catalog_cache(db, empresa_id)
        return {"servicio_id": str(servicio.id), "status": "error", "error": str(exc), "raw_response": raw_content}

    # ─────────────────────────────────────────────────────────────
    # Asegurar AST por opción faltante + merge inconsistencias
    # ─────────────────────────────────────────────────────────────
    expected_ids = {str(op.id) for op in opciones}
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
                "evidence": {"source_text": "missing_in_response"},
            }
        )
        parsed_opciones.append(
            PricingFormulaAST(
                opcion_servicio_id=missing_id,
                currency=pricing_params.currency,
                applies_when={},
                constants={},
                formula={"sum": [0, 0]},
                metadata=PricingMetadata(description="Falta fórmula de pricing en la respuesta; placeholder a 0."),
            )
        )

    if extra_inconsistencias:
        inconsistencias.extend(extra_inconsistencias)

    # Si hay varias opciones y ninguna tiene applies_when ni vars en fórmula, no es determinista.
    if len(parsed_opciones) > 1:
        def _vars_in_formula(node: Any) -> Set[str]:
            acc: Set[str] = set()
            _collect_to_set(node, acc)
            return acc
        no_selectors = all(
            (not (pf.applies_when or {})) and not _vars_in_formula(pf.formula)
            for pf in parsed_opciones
        )
        if no_selectors:
            inconsistencias.append(
                {
                    "severity": "warning",
                    "message": "Opciones sin reglas de selección ni variables; no es determinista elegir opción.",
                    "affects_pricing": True,
                    "suggested_action": "Añadir applies_when o variables selectoras (p.ej. rango_m2, tipo_colchon).",
                    "scope": {"level": "service", "opcion_servicio_id": None},
                    "evidence": {"opciones": [pf.opcion_servicio_id for pf in parsed_opciones]},
                }
            )

    # Variables declaradas pero no usadas en fórmulas/applies_when/post_pricing
    declared_vars: Set[str] = {getattr(v, "name", "") for v in vars_list if getattr(v, "name", None)}
    used_vars: Set[str] = set()

    for pf in parsed_opciones:
        _collect_to_set(pf.formula, used_vars)
        # aplica también vars usadas en applies_when
        if isinstance(pf.applies_when, dict):
            used_vars.update({k for k in pf.applies_when.keys() if isinstance(k, str)})
    # post_pricing_rule vars (pred) si viene dict
    if isinstance(post_rule_raw, dict):
        pr = post_rule_raw.get("post_pricing_rule") if isinstance(post_rule_raw.get("post_pricing_rule"), dict) else None
        pred = pr.get("applies_when", {}).get("pred") if isinstance(pr, dict) else None
        if isinstance(pred, dict):
            _collect_to_set(pred, used_vars)
        elif isinstance(pred, list):
            _collect_to_set({"and": pred}, used_vars)
    # post_pricing_rule vars (pred) si viene dict
    # (duplicado) mantenido por claridad

    unused_vars = sorted(v for v in declared_vars if v and v not in used_vars)
    if unused_vars:
        inconsistencias.append(
            {
                "severity": "warning",
                "message": "Variables declaradas en pricing_params sin uso en fórmulas/applies_when/post_pricing.",
                "affects_pricing": False,
                "suggested_action": "Eliminar variables no usadas o incorporarlas a la fórmula si son necesarias.",
                "scope": {"level": "service", "opcion_servicio_id": None},
                "evidence": {"unused_vars": unused_vars},
            }
        )

    # Limpia avisos ya reparados (string en operador, vars con comillas)
    inconsistencias = _clean_resolved_inconsistencias(inconsistencias, parsed_opciones)

    # ─────────────────────────────────────────────────────────────
    # Persistencia
    # ─────────────────────────────────────────────────────────────
    pricing_params.servicio_id = str(servicio.id)
    servicio.pricing_params = pricing_params.dict()
    # Persistimos la regla post_pricing en el campo post_pricing_formula (se usa como JSON crudo).
    servicio.post_pricing_formula = post_rule_raw if post_rule_raw else None
    servicio.post_pricing_params = post_pricing_params.dict()

    # Adjunta post_pricing_rule solo si aporta algo; si es "none" sin inconsistencias, se omite pero se deja inconsistencia informativa.
    pr_block = post_rule_raw if post_rule_raw else None
    if isinstance(pr_block, dict):
        pr_inner = pr_block.get("post_pricing_rule") if isinstance(pr_block.get("post_pricing_rule"), dict) else {}
        rule_type = (pr_inner.get("rule") or {}).get("type") if isinstance(pr_inner, dict) else None
        if rule_type == "none" and not post_rule_inconsistencias:
            pr_block = None
            inconsistencias.append(
                {
                    "severity": "info",
                    "message": "Regla post_pricing devuelta como 'none' (no aplica ajustes).",
                    "affects_pricing": False,
                    "suggested_action": "Si esperabas un ajuste de precio, revisa la fuente o ajusta manualmente la post_pricing_rule.",
                    "scope": {"level": "service", "opcion_servicio_id": None},
                    "evidence": {"post_pricing_rule": pr_inner},
                }
            )

    servicio.pricing_inconsistencias = _json_safe({
        "items": inconsistencias,
        "post_pricing_rule": pr_block,
        "post_pricing_rule_inconsistencias": post_rule_inconsistencias,
    })

    opciones_by_id = {str(op.id): op for op in opciones}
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
    try:
        CacheCentral.clear_like(db, f"pricing_ast_v2:svc_ctx:{empresa_id}:%")
    except Exception as exc_cache:
        logger.warning("[pricing_rebuild_v2] fallo limpiando cache de svc_ctx: %s", exc_cache)

    return {
        "servicio_id": str(servicio.id),
        "status": "ok",
        "pricing_params_version": servicio.pricing_params_version,
        "opciones_actualizadas": len(parsed_opciones),
        "inconsistencias": servicio.pricing_inconsistencias,
    }
