from __future__ import annotations

import inspect
import json
import ast as py_ast
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Set, Tuple
from app.utils.logger import logger

ALLOWED_OPS: Set[str] = {
    "sum", "mul", "sub", "div", "if", "max", "min", "round", "percent",
    "gt", "gte", "lt", "lte", "and", "or", "var"
}

POST_ALLOWED_OPS: Set[str] = {
    "var", "and", "or", "not", "eq", "gt", "gte", "lt", "lte",
    "year", "month", "day", "date_between"
}

# Operadores que DEBEN llevar lista de longitud fija
OPS_EXPECT_LIST_3: Set[str] = {"if"}

# Operadores que ACEPTAN string
OPS_EXPECT_STRING: Set[str] = {"var"}


# ─────────────────────────────────────────────────────────────
# Generic utilities (contractual, no heuristics)
# ─────────────────────────────────────────────────────────────

def _strip_wrapping_quotes(s: str, max_rounds: int = 3) -> str:
    """
    Quita comillas envolventes repetidas:  "'x'" -> x,  "\"x\"" -> x.
    """
    s2 = (s or "").strip()
    for _ in range(max_rounds):
        if len(s2) >= 2 and s2[0] == s2[-1] and s2[0] in ("'", '"'):
            s2 = s2[1:-1].strip()
        else:
            break
    return s2


def strip_inner_quotes_in_var_nodes(node: Any) -> Any:
    """Quita comillas envolventes en nombres de var: \"'x'\" -> \"x\" (hasta 3 rondas)."""
    def clean(s: str) -> str:
        return _strip_wrapping_quotes(s)

    if isinstance(node, dict):
        out = {}
        for k, v in node.items():
            if k == "var" and isinstance(v, str):
                out[k] = clean(v)
            else:
                out[k] = strip_inner_quotes_in_var_nodes(v)
        return out
    if isinstance(node, list):
        return [strip_inner_quotes_in_var_nodes(x) for x in node]
    return node


def _try_parse_string_ast(s: str) -> Tuple[Optional[Any], Optional[str]]:
    """
    Intenta parsear un string que parece dict/list.
    - Primero JSON (json.loads)
    - Luego Python literal seguro (ast.literal_eval) para casos con comillas simples.
    Devuelve (obj, parser_used) o (None, None).
    """
    raw = (s or "").strip()
    if not raw or (not raw.startswith("{") and not raw.startswith("[")):
        return None, None

    # 1) JSON
    try:
        obj = json.loads(raw)
        if isinstance(obj, (dict, list)):
            return obj, "json"
    except Exception:
        pass

    # 2) Python literal (single quotes etc.)
    try:
        obj = py_ast.literal_eval(raw)
        if isinstance(obj, (dict, list)):
            return obj, "literal_eval"
    except Exception:
        pass

    return None, None


def parse_stringified_ast_in_ops(node: Any, allowed_ops: Set[str]) -> Any:
    """
    Convierte AST metido como string en posición de operador:
      {"max": "[{'sub': ...}, 0]"} -> {"max": [ {"sub": ...}, 0 ]}
    Recursivo y determinista.
    """
    if isinstance(node, dict):
        out = {}
        for k, v in node.items():
            v2 = v
            if k in allowed_ops and isinstance(v, str):
                parsed, _ = _try_parse_string_ast(v)
                if parsed is not None:
                    v2 = parsed
            out[k] = parse_stringified_ast_in_ops(v2, allowed_ops)
        return out
    if isinstance(node, list):
        return [parse_stringified_ast_in_ops(x, allowed_ops) for x in node]
    return node


def contains_normalize_literal(node: Any) -> bool:
    """Prohíbe que aparezca 'normalize(' literal en cualquier parte del JSON."""
    if isinstance(node, str):
        return "normalize(" in node.lower()
    if isinstance(node, dict):
        for k, v in node.items():
            if isinstance(k, str) and "normalize(" in k.lower():
                return True
            if contains_normalize_literal(v):
                return True
        return False
    if isinstance(node, list):
        return any(contains_normalize_literal(x) for x in node)
    return False


def has_string_in_operator_position(node: Any, allowed_ops: Set[str]) -> bool:
    """
    Detecta strings donde debería haber AST.
    Usa únicamente las listas OPS_EXPECT_STRING y OPS_EXPECT_LIST_3.
    El resto de operadores en allowed_ops se asumen como operadores de lista.
    """

    def walk(n: Any) -> bool:
        if isinstance(n, dict):
            for k, v in n.items():

                # --- OPERADORES ---
                if k in allowed_ops:

                    # 1) Operadores que aceptan STRING (ej. var)
                    if k in OPS_EXPECT_STRING:
                        if not isinstance(v, str):
                            return True
                        continue

                    # 2) Operadores de lista fija (ej. if)
                    if k in OPS_EXPECT_LIST_3:
                        if not isinstance(v, list) or len(v) != 3:
                            return True
                        if any(walk(x) for x in v):
                            return True
                        continue

                    # 3) Resto de operadores → lista de expresiones
                    if isinstance(v, str):
                        return True
                    if not isinstance(v, list):
                        return True
                    if any(walk(x) for x in v):
                        return True
                    continue

                # --- NO OPERADORES (metadata, constants, etc.) ---
                if walk(v):
                    return True

            return False

        if isinstance(n, list):
            return any(walk(x) for x in n)

        return False

    return walk(node)

def collect_vars(node: Any, out: Set[str]) -> None:
    """Recoge {"var":"X"} en un árbol."""
    if isinstance(node, dict):
        if "var" in node and isinstance(node["var"], str):
            out.add(node["var"])
        for v in node.values():
            collect_vars(v, out)
    elif isinstance(node, list):
        for v in node:
            collect_vars(v, out)


# ─────────────────────────────────────────────────────────────
# Default sanitizer
# ─────────────────────────────────────────────────────────────

def default_sanitizer(obj: Any) -> Any:
    """
    Limpieza básica y segura de outputs del LLM:
    - Si el modelo devuelve un string JSON, intentamos parsearlo.
    - Normalizamos {"var": "..."} quitando comillas internas (hasta 3 rondas).
    - Parseamos sub-AST serializado como string en posición de operador.
    """
    if isinstance(obj, str):
        try:
            obj = json.loads(obj)
        except Exception:
            return obj

    obj = strip_inner_quotes_in_var_nodes(obj)
    obj = parse_stringified_ast_in_ops(obj, ALLOWED_OPS)
    return obj


def make_placeholder_rule(
    *,
    opcion_servicio_id: str,
    currency: str,
    option_name: str,
    source_text: str,
    reason: str,
) -> Dict[str, Any]:
    """
    Placeholder seguro para PricingFormulaAST cuando no se puede reparar la regla.
    """
    return {
        "opcion_servicio_id": str(opcion_servicio_id),
        "currency": currency,
        "constants": {},
        "applies_when": {},
        "formula": {"sum": [0, 0]},
        "metadata": {
            "option_name": option_name or None,
            "source_text": source_text or "",
            "description": f"Placeholder=0. Motivo: {reason}",
        },
    }


def make_inconsistencia_error(
    *,
    servicio_id: str,
    opcion_servicio_id: str,
    message: str,
    prompt: str,
    raw_rule: Any,
    errors: List[str],
) -> Dict[str, Any]:
    """
    Formato de inconsistencia estándar para errores irrecuperables en una opción.
    """
    source_text = ""
    if isinstance(raw_rule, dict):
        meta = raw_rule.get("metadata")
        if isinstance(meta, dict):
            source_text = meta.get("source_text") or ""

    return {
        "severity": "error",
        "message": message,
        "affects_pricing": True,
        "suggested_action": "Revisar la opción y repetir el rebuild.",
        "scope": {"level": "option", "opcion_servicio_id": opcion_servicio_id or None},
        "evidence": {
            "source_text": source_text,
            "errors": errors,
            "raw_rule": raw_rule,
            "prompt": prompt,
            "servicio_id": servicio_id,
        },
    }


# ─────────────────────────────────────────────────────────────
# Model caller abstraction
# ─────────────────────────────────────────────────────────────

class LLMJsonCaller:
    """
    Wrapper mínimo sobre tu llm_client.generate_json(prompt),
    con soporte opcional de override de modelo/deployment.
    """
    def __init__(self, llm_client: Any):
        self.llm_client = llm_client

    def generate_json(self, prompt: str, model: Optional[str] = None) -> Any:
        meth = getattr(self.llm_client, "generate_json", None)
        if not callable(meth):
            raise RuntimeError("llm_client no tiene generate_json(prompt).")

        if model is not None:
            try:
                sig = inspect.signature(meth)
                for param in ("model", "deployment", "azure_deployment"):
                    if param in sig.parameters:
                        return meth(prompt, **{param: model})
            except Exception:
                pass

        return meth(prompt)


# ─────────────────────────────────────────────────────────────
# Generic repair prompts (BASE)
# ─────────────────────────────────────────────────────────────

def repair_prompt_formula_only(
    *,
    currency: str,
    input_vars: List[str],
    constants: Dict[str, Any],
    applies_when: Dict[str, Any],
    source_text: str,
    errors: List[str],
) -> str:
    return f"""
Devuelve EXCLUSIVAMENTE un JSON válido con esta estructura exacta:
{{ "formula": {{}} }}

CONTRATO:
- Operadores permitidos: {sorted(ALLOWED_OPS)}
- PROHIBIDO strings dentro de operadores.
- PROHIBIDO 'normalize(' literal.
- {{ "var":"X" }} solo si X ∈ INPUTS ∪ CONSTANTS.
- PROHIBIDO variables derivadas. Si necesitas excedentes: usa sub/max como subexpresión.

INPUTS:
{json.dumps(input_vars, ensure_ascii=False)}

CONSTANTS:
{json.dumps(list(constants.keys()), ensure_ascii=False)}

applies_when (contexto):
{json.dumps(applies_when, ensure_ascii=False)}

currency: {currency}

TEXTO LITERAL:
{source_text}

ERRORES:
{json.dumps(errors, ensure_ascii=False)}

Devuelve SOLO "formula".
""".strip()


def repair_prompt_constants_only(
    *,
    input_vars: List[str],
    source_text: str,
    errors: List[str],
) -> str:
    return f"""
Devuelve EXCLUSIVAMENTE un JSON válido con esta estructura exacta:
{{ "constants": {{}} }}

CONTRATO:
- constants es dict de números explícitos del texto.
- NO inventar constantes.
- No incluyas variables input.

INPUTS (existentes):
{json.dumps(input_vars, ensure_ascii=False)}

TEXTO LITERAL:
{source_text}

ERRORES:
{json.dumps(errors, ensure_ascii=False)}

Devuelve SOLO "constants".
""".strip()


def repair_prompt_applies_when_only(
    *,
    input_vars: List[str],
    source_text: str,
    errors: List[str],
) -> str:
    return f"""
Devuelve EXCLUSIVAMENTE un JSON válido con esta estructura exacta:
{{ "applies_when": {{}} }}

CONTRATO:
- applies_when SOLO puede usar keys que estén en INPUTS.
- Valores permitidos:
  - rango: {{"min": number|null, "max": number|null}}
  - eq: {{"eq": "<valor_literal>"}} (solo si input es choice)
- No inventes keys.
- No uses normalize(...) literal.

INPUTS:
{json.dumps(input_vars, ensure_ascii=False)}

TEXTO LITERAL:
{source_text}

ERRORES:
{json.dumps(errors, ensure_ascii=False)}

Devuelve SOLO "applies_when".
""".strip()


# ─────────────────────────────────────────────────────────────
# Engine configuration
# ─────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class RepairModels:
    mini: str
    strong: str  # gpt-4o


@dataclass(frozen=True)
class RepairPlan:
    # bucles con mini antes de declarar KO
    max_mini_steps: int = 3

    # uso de strong como último intento
    use_strong_for_formula: bool = True

    # comportamiento cuando algo no se puede reparar
    degrade_to_placeholder_on_fail: bool = True

    # validaciones contractuales extra (además de las que ya haces)
    forbid_derived_input_vars: bool = True
    derived_var_suffixes: Tuple[str, ...] = ("_adicionales", "_excedentes", "_restantes")

    # si detectas strings en operadores, en vez de “intentar parsear heurísticamente”:
    # fuerzas rehacer formula sí o sí, y si persiste => placeholder
    hard_fail_on_string_ops: bool = True

    # limpieza contractual (aparte del sanitizer)
    strip_quotes_in_var_nodes: bool = True


# ─────────────────────────────────────────────────────────────
# Option rule validator + repair engine (reusable)
# ─────────────────────────────────────────────────────────────

class OptionRuleEngine:
    """
    Motor genérico para validar/reparar reglas por opción.
    """

    def __init__(
        self,
        *,
        caller: LLMJsonCaller,
        models: RepairModels,
        plan: RepairPlan,
        sanitizer: Callable[[Any], Any],
    ):
        self.caller = caller
        self.models = models
        self.plan = plan
        self.sanitizer = sanitizer

    def _safe_generate_json(self, prompt: str) -> Any:
        """
        Intento con mini; si el modelo devuelve JSON inválido (ValueError), retry con strong.
        """
        try:
            return self.caller.generate_json(prompt, model=self.models.mini)
        except ValueError:
            return self.caller.generate_json(prompt, model=self.models.strong)

    def validate(
        self,
        rule: Dict[str, Any],
        *,
        input_vars: Set[str],
    ) -> Tuple[bool, List[str]]:
        errors: List[str] = []

        for k in ("opcion_servicio_id", "currency", "constants", "applies_when", "formula", "metadata"):
            if k not in rule:
                errors.append(f"missing_key:{k}")

        if contains_normalize_literal(rule):
            errors.append("contains_normalize_literal")

        if has_string_in_operator_position(rule.get("formula"), ALLOWED_OPS):
            errors.append("string_in_operator_position")

        if not isinstance(rule.get("currency"), str):
            errors.append("currency_not_string")

        constants = rule.get("constants")
        if constants is None:
            constants = {}
        if not isinstance(constants, dict):
            errors.append("constants_not_dict")
            constants = {}

        applies_when = rule.get("applies_when")
        if applies_when is None:
            applies_when = {}
        if not isinstance(applies_when, dict):
            errors.append("applies_when_not_dict")
            applies_when = {}

        for k in applies_when.keys():
            if k not in input_vars:
                errors.append(f"applies_when_uses_undeclared_input:{k}")

        used: Set[str] = set()
        collect_vars(rule.get("formula"), used)
        allowed_syms = set(input_vars) | set(constants.keys())
        for v in used:
            if v not in allowed_syms:
                errors.append(f"var_not_declared:{v}")

        def check_var_types(n: Any) -> None:
            if isinstance(n, dict):
                if "var" in n and not isinstance(n["var"], str):
                    errors.append("var_value_not_string")
                for vv in n.values():
                    check_var_types(vv)
            elif isinstance(n, list):
                for vv in n:
                    check_var_types(vv)

        check_var_types(rule.get("formula"))

        return (len(errors) == 0), errors

    def repair_one(
        self,
        *,
        rule: Dict[str, Any],
        input_vars: Set[str],
        input_vars_list: List[str],
        source_text: str,
        currency: str,
    ) -> Tuple[Dict[str, Any], bool, List[str]]:
        """
        Devuelve (rule_final, ok, errors_final).
        """
        rule = self.sanitizer(rule)
        ok, errs = self.validate(rule, input_vars=input_vars)
        if errs:
            logger.info("[OptionRuleEngine] Initial validation failed: %s,%s", rule, errs, extra={"pretty": True})
            if ok:
                return rule, True, []

        if "string_in_operator_position" in errs and self.plan.use_strong_for_formula:
            constants = rule.get("constants") if isinstance(rule.get("constants"), dict) else {}
            applies_when = rule.get("applies_when") if isinstance(rule.get("applies_when"), dict) else {}

            p = repair_prompt_formula_only(
                currency=currency,
                input_vars=input_vars_list,
                constants=constants,
                applies_when=applies_when,
                source_text=source_text,
                errors=errs,
            )
            repaired = self.caller.generate_json(p, model=self.models.strong)
            repaired = self.sanitizer(repaired)

            if isinstance(repaired, dict) and "formula" in repaired:
                rule["formula"] = repaired["formula"]

            ok2, errs2 = self.validate(rule, input_vars=input_vars)
            if ok2:
                return rule, True, []

            return rule, False, errs2

        for _ in range(self.plan.max_mini_steps):
            constants = rule.get("constants") if isinstance(rule.get("constants"), dict) else {}
            applies_when = rule.get("applies_when") if isinstance(rule.get("applies_when"), dict) else {}

            if (
                any(e.startswith("var_not_declared:") for e in errs)
                or "string_in_operator_position" in errs
                or "var_value_not_string" in errs
            ):
                p = repair_prompt_formula_only(
                    currency=currency,
                    input_vars=input_vars_list,
                    constants=constants,
                    applies_when=applies_when,
                    source_text=source_text,
                    errors=errs,
                )
                repaired = self._safe_generate_json(p)
                repaired = self.sanitizer(repaired)
                if isinstance(repaired, dict) and "formula" in repaired:
                    rule["formula"] = repaired["formula"]

            if "constants_not_dict" in errs:
                p = repair_prompt_constants_only(
                    input_vars=input_vars_list,
                    source_text=source_text,
                    errors=errs,
                )
                repaired = self._safe_generate_json(p)
                repaired = self.sanitizer(repaired)
                if isinstance(repaired, dict) and isinstance(repaired.get("constants"), dict):
                    rule["constants"] = repaired["constants"]

            if any(e.startswith("applies_when_uses_undeclared_input:") for e in errs) or "applies_when_not_dict" in errs:
                p = repair_prompt_applies_when_only(
                    input_vars=input_vars_list,
                    source_text=source_text,
                    errors=errs,
                )
                repaired = self._safe_generate_json(p)
                repaired = self.sanitizer(repaired)
                if isinstance(repaired, dict) and isinstance(repaired.get("applies_when"), dict):
                    rule["applies_when"] = repaired["applies_when"]

            ok, errs = self.validate(rule, input_vars=input_vars)
            if ok:
                return rule, True, []

        if self.plan.use_strong_for_formula:
            constants = rule.get("constants") if isinstance(rule.get("constants"), dict) else {}
            applies_when = rule.get("applies_when") if isinstance(rule.get("applies_when"), dict) else {}
            p = repair_prompt_formula_only(
                currency=currency,
                input_vars=input_vars_list,
                constants=constants,
                applies_when=applies_when,
                source_text=source_text,
                errors=errs,
            )
            repaired = self.caller.generate_json(p, model=self.models.strong)
            repaired = self.sanitizer(repaired)
            if isinstance(repaired, dict) and "formula" in repaired:
                rule["formula"] = repaired["formula"]

            ok, errs = self.validate(rule, input_vars=input_vars)
            if ok:
                return rule, True, []

        return rule, False, errs


# ─────────────────────────────────────────────────────────────
# PostPricingRuleEngine (modular) — con plan igual que OptionRuleEngine
# ─────────────────────────────────────────────────────────────

def post_repair_prompt_pred_only(*, variables: List[str], source_text: str, errors: List[str]) -> str:
    return f"""
Devuelve EXCLUSIVAMENTE un JSON válido con esta estructura:
{{ "pred": {{}} }}

CONTRATO:
- Operadores permitidos: {sorted(POST_ALLOWED_OPS)}
- PROHIBIDO strings dentro de operadores.
- PROHIBIDO 'normalize(' literal.
- {{ "var":"X" }} solo si X ∈ variables permitidas.

variables:
{json.dumps(variables, ensure_ascii=False)}

Texto:
{source_text}

Errores:
{json.dumps(errors, ensure_ascii=False)}

Devuelve SOLO pred.
""".strip()


def post_repair_prompt_rule_only(*, source_text: str, errors: List[str]) -> str:
    return f"""
Devuelve EXCLUSIVAMENTE un JSON válido con esta estructura:
{{ "rule": {{ "type": "none|percentage|fixed", "direction": "discount|surcharge|null", "value": 0 }} }}

CONTRATO:
- Si no es determinista -> type="none", direction=null, value=0
- percentage/fixed -> value positivo y direction obligatorio
- NO inventes valores

Texto:
{source_text}

Errores:
{json.dumps(errors, ensure_ascii=False)}

Devuelve SOLO rule.
""".strip()


class PostPricingRuleEngine:
    """
    Motor modular para post_pricing_rule.
    - Incluye plan (igual que OptionRuleEngine) para controlar bucles y estrategia.
    """

    def __init__(self, *, caller: LLMJsonCaller, models: RepairModels, plan: RepairPlan | None = None):
        self.caller = caller
        self.models = models
        self.plan = plan or RepairPlan()

    def _safe_generate_json(self, prompt: str) -> Any:
        """mini -> si JSON inválido -> strong"""
        try:
            return self.caller.generate_json(prompt, model=self.models.mini)
        except ValueError:
            return self.caller.generate_json(prompt, model=self.models.strong)

    def validate(self, obj: Any, *, allowed_vars: Optional[Set[str]] = None) -> Tuple[bool, List[str]]:
        errors: List[str] = []
        if not isinstance(obj, dict):
            return False, ["post_rule_not_dict"]

        pr = obj.get("post_pricing_rule")
        if not isinstance(pr, dict):
            return False, ["missing_post_pricing_rule"]

        for k in ("variables", "applies_when", "rule", "metadata"):
            if k not in pr:
                errors.append(f"missing_post_key:{k}")

        if contains_normalize_literal(obj):
            errors.append("contains_normalize_literal")

        applies_when = pr.get("applies_when") or {}
        if not isinstance(applies_when, dict):
            errors.append("post_applies_when_not_dict")
            applies_when = {}

        pred = applies_when.get("pred", {})
        if pred is None:
            pred = {}
        if not isinstance(pred, dict):
            errors.append("post_pred_not_dict")

        if has_string_in_operator_position(pred, POST_ALLOWED_OPS):
            errors.append("post_string_in_operator_position")

        rule = pr.get("rule") or {}
        if not isinstance(rule, dict):
            errors.append("post_rule_not_dict")
            rule = {}

        rtype = rule.get("type")
        direction = rule.get("direction")
        value = rule.get("value")

        if rtype not in ("none", "percentage", "fixed"):
            errors.append("post_rule_type_invalid")

        if rtype != "none":
            if direction not in ("discount", "surcharge"):
                errors.append("post_rule_direction_invalid")
            if not isinstance(value, (int, float)) or value < 0:
                errors.append("post_rule_value_invalid")

        if allowed_vars is None:
            allowed_vars = set(pr.get("variables") or [])
        used_vars: Set[str] = set()
        collect_vars(pred, used_vars)
        for v in used_vars:
            if v not in allowed_vars:
                errors.append(f"post_var_not_allowed:{v}")

        return (len(errors) == 0), errors

    def degrade_to_none(self, *, servicio_id: str, source_text: str, why: str) -> Dict[str, Any]:
        return {
            "servicio_id": servicio_id,
            "post_pricing_rule": {
                "variables": [],
                "applies_when": {"pred": {}},
                "rule": {"type": "none", "direction": None, "value": 0},
                "metadata": {"source_text": source_text or "", "note": why},
            },
            "inconsistencias": [
                {
                    "severity": "warning",
                    "message": f"post_pricing_rule inválido tras repairs; degradado a none. Motivo: {why}",
                    "suggested_action": "Revisar condiciones especiales y reintentar.",
                    "evidence": {"source_text": source_text or ""},
                }
            ],
        }

    def build(
        self,
        *,
        servicio_id: str,
        prompt: str,
        source_text: str,
        allowed_vars: Optional[Set[str]] = None,
    ) -> Tuple[Dict[str, Any], Any]:
        # 1) Generación inicial (safe)
        obj = self._safe_generate_json(prompt)
        obj = strip_inner_quotes_in_var_nodes(obj)
        obj = parse_stringified_ast_in_ops(obj, POST_ALLOWED_OPS)

        ok, errs = self.validate(obj, allowed_vars=allowed_vars)
        if ok:
            return obj, obj.get("inconsistencias") if isinstance(obj, dict) else None

        if "post_string_in_operator_position" in errs and self.plan.hard_fail_on_string_ops:
            try:
                obj2 = self.caller.generate_json(prompt, model=self.models.strong)
                obj2 = strip_inner_quotes_in_var_nodes(obj2)
                obj2 = parse_stringified_ast_in_ops(obj2, POST_ALLOWED_OPS)
                ok2, errs2 = self.validate(obj2, allowed_vars=allowed_vars)
                if ok2:
                    return obj2, obj2.get("inconsistencias") if isinstance(obj2, dict) else None
                obj = obj2
                errs = errs2
            except Exception:
                pass

        if isinstance(obj, dict) and isinstance(obj.get("post_pricing_rule"), dict):
            pr = obj["post_pricing_rule"]
            if allowed_vars is not None:
                variables = sorted(allowed_vars)
                pr["variables"] = variables
            else:
                variables = pr.get("variables") or []
            meta = pr.get("metadata") if isinstance(pr.get("metadata"), dict) else {}
            st = meta.get("source_text") or source_text or ""

            for _ in range(self.plan.max_mini_steps):
                p_pred = post_repair_prompt_pred_only(variables=variables, source_text=st, errors=errs)
                repaired_pred = self._safe_generate_json(p_pred)
                repaired_pred = strip_inner_quotes_in_var_nodes(repaired_pred)
                repaired_pred = parse_stringified_ast_in_ops(repaired_pred, POST_ALLOWED_OPS)
                if isinstance(repaired_pred, dict) and isinstance(repaired_pred.get("pred"), dict):
                    pr["applies_when"] = {"pred": repaired_pred["pred"]}

                p_rule = post_repair_prompt_rule_only(source_text=st, errors=errs)
                repaired_rule = self._safe_generate_json(p_rule)
                repaired_rule = strip_inner_quotes_in_var_nodes(repaired_rule)
                repaired_rule = parse_stringified_ast_in_ops(repaired_rule, POST_ALLOWED_OPS)
                if isinstance(repaired_rule, dict) and isinstance(repaired_rule.get("rule"), dict):
                    pr["rule"] = repaired_rule["rule"]

                obj = {"servicio_id": servicio_id, "post_pricing_rule": pr, "inconsistencias": []}
                ok, errs = self.validate(obj, allowed_vars=allowed_vars)
                if ok:
                    return obj, []

            try:
                p_pred = post_repair_prompt_pred_only(variables=variables, source_text=st, errors=errs)
                repaired_pred = self.caller.generate_json(p_pred, model=self.models.strong)
                repaired_pred = strip_inner_quotes_in_var_nodes(repaired_pred)
                repaired_pred = parse_stringified_ast_in_ops(repaired_pred, POST_ALLOWED_OPS)
                if isinstance(repaired_pred, dict) and isinstance(repaired_pred.get("pred"), dict):
                    pr["applies_when"] = {"pred": repaired_pred["pred"]}

                p_rule = post_repair_prompt_rule_only(source_text=st, errors=errs)
                repaired_rule = self.caller.generate_json(p_rule, model=self.models.strong)
                repaired_rule = strip_inner_quotes_in_var_nodes(repaired_rule)
                repaired_rule = parse_stringified_ast_in_ops(repaired_rule, POST_ALLOWED_OPS)
                if isinstance(repaired_rule, dict) and isinstance(repaired_rule.get("rule"), dict):
                    pr["rule"] = repaired_rule["rule"]

                obj = {"servicio_id": servicio_id, "post_pricing_rule": pr, "inconsistencias": []}
                ok, errs = self.validate(obj, allowed_vars=allowed_vars)
                if ok:
                    return obj, []
            except Exception:
                pass

            degraded = self.degrade_to_none(servicio_id=servicio_id, source_text=st, why=";".join(errs))
            return degraded, degraded.get("inconsistencias")

        degraded = self.degrade_to_none(servicio_id=servicio_id, source_text=source_text, why=";".join(errs))
        return degraded, degraded.get("inconsistencias")
