# ast_repair.py
from __future__ import annotations

import ast as py_ast
import copy
import json
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

ALLOWED_OPS = {"sum", "mul", "sub", "div", "if", "max", "min", "round", "percent"}


# -----------------------------
# Report structures
# -----------------------------
@dataclass(frozen=True)
class RepairAction:
    kind: str  # "strip_var_quotes" | "parse_string_ast"
    path: str
    before: str
    after: str
    parser_used: Optional[str] = None  # "json" | "literal_eval" | None


@dataclass(frozen=True)
class RepairIssue:
    severity: str  # "warning" | "error"
    path: str
    message: str
    value_preview: str


@dataclass
class RepairResult:
    repaired_rule: Dict[str, Any]
    actions: List[RepairAction]
    issues: List[RepairIssue]


# -----------------------------
# Public API
# -----------------------------
def repair_before_validate(rule_dict: Dict[str, Any]) -> RepairResult:
    """
    Repair pass determinista:
    - Corrige {"var": "'x'"} -> {"var":"x"}
    - Corrige operadores con sub-AST serializado como string: {"max":"[{'sub':...},0]"} -> {"max":[{"sub":...},0]}
    """
    if not isinstance(rule_dict, dict):
        raise TypeError("rule_dict debe ser un dict.")

    repaired = copy.deepcopy(rule_dict)
    actions: List[RepairAction] = []
    issues: List[RepairIssue] = []

    if "formula" in repaired:
        repaired["formula"] = _repair_ast(repaired["formula"], "formula", actions, issues)

    return RepairResult(repaired_rule=repaired, actions=actions, issues=issues)


# -----------------------------
# Core repair logic
# -----------------------------
def _repair_ast(node: Any, path: str, actions: List[RepairAction], issues: List[RepairIssue]) -> Any:
    if isinstance(node, dict):
        # 1) repair "var"
        if "var" in node:
            node = dict(node)  # no mutar in-place por seguridad
            node["var"] = _repair_var_name(node.get("var"), f"{path}.var", actions, issues)

        # 2) repair operator values that are strings containing AST
        out: Dict[str, Any] = {}
        for k, v in node.items():
            v2 = v

            if k in ALLOWED_OPS and isinstance(v, str):
                parsed, parser_used = _try_parse_string_ast(v)
                if parsed is not None:
                    actions.append(
                        RepairAction(
                            kind="parse_string_ast",
                            path=f"{path}.{k}",
                            before=_preview(v),
                            after=_preview_type(parsed),
                            parser_used=parser_used,
                        )
                    )
                    v2 = parsed
                else:
                    # looks like structure but failed parsing -> issue (if it looks like it)
                    s = v.strip()
                    if s.startswith("{") or s.startswith("["):
                        issues.append(
                            RepairIssue(
                                severity="warning",
                                path=f"{path}.{k}",
                                message="No se pudo parsear string que parece AST; se deja tal cual.",
                                value_preview=_preview(v),
                            )
                        )

            out[k] = _repair_ast(v2, f"{path}.{k}", actions, issues)

        return out

    if isinstance(node, list):
        return [_repair_ast(item, f"{path}[{i}]", actions, issues) for i, item in enumerate(node)]

    # primitives: str/int/float/bool/None
    return node


def _repair_var_name(value: Any, path: str, actions: List[RepairAction], issues: List[RepairIssue]) -> Any:
    if not isinstance(value, str):
        return value

    original = value
    s = value.strip()

    # Remove wrapping quotes repeatedly (max 3)
    for _ in range(3):
        if len(s) >= 2 and ((s[0] == s[-1] == "'") or (s[0] == s[-1] == '"')):
            s = s[1:-1].strip()
        else:
            break

    if s != original:
        actions.append(
            RepairAction(
                kind="strip_var_quotes",
                path=path,
                before=_preview(original),
                after=_preview(s),
                parser_used=None,
            )
        )

    if not s:
        issues.append(
            RepairIssue(
                severity="error",
                path=path,
                message="Nombre de variable vacío tras normalizar comillas.",
                value_preview=_preview(original),
            )
        )
        return value

    return s


def _try_parse_string_ast(s: str) -> Tuple[Optional[Any], Optional[str]]:
    """
    Intenta parsear un string que parece dict/list.
    Devuelve (parsed_obj, parser_used) o (None, None).
    """
    raw = s.strip()
    if not raw or (not raw.startswith("{") and not raw.startswith("[")):
        return None, None

    # 1) JSON
    try:
        obj = json.loads(raw)
        if isinstance(obj, (dict, list)):
            return obj, "json"
    except Exception:
        pass

    # 2) Python literal (single quotes, dict/list)
    try:
        obj = py_ast.literal_eval(raw)
        if isinstance(obj, (dict, list)):
            return obj, "literal_eval"
    except Exception:
        pass

    return None, None


def _preview(x: Any, limit: int = 200) -> str:
    try:
        txt = x if isinstance(x, str) else json.dumps(x, ensure_ascii=False)
    except Exception:
        txt = repr(x)
    txt = txt.replace("\n", "\\n")
    return (txt[: limit - 1] + "…") if len(txt) > limit else txt


def _preview_type(x: Any) -> str:
    # For logs: show type + short preview
    t = type(x).__name__
    return f"<{t}> " + _preview(x)


# -----------------------------
# Quick demo (optional)
# -----------------------------
if __name__ == "__main__":
    bad = {
        "formula": {
            "sum": [
                {"mul": [{"var": "'superficie_total'"}, 31]},
                {
                    "mul": [
                        {"max": "[{'sub': [{'var': 'banos_total'}, 3]}, 0]"},
                        {"var": "'recargo_bano'"},
                    ]
                },
            ]
        }
    }

    res = repair_before_validate(bad)
    print(json.dumps(res.repaired_rule, ensure_ascii=False, indent=2))
    print("ACTIONS:", len(res.actions))
    for a in res.actions:
        print(a)
    print("ISSUES:", len(res.issues))
    for i in res.issues:
        print(i)
# ast_repair.py
from __future__ import annotations

import ast as py_ast
import copy
import json
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

ALLOWED_OPS = {"sum", "mul", "sub", "div", "if", "max", "min", "round", "percent"}


# -----------------------------
# Report structures
# -----------------------------
@dataclass(frozen=True)
class RepairAction:
    kind: str  # "strip_var_quotes" | "parse_string_ast"
    path: str
    before: str
    after: str
    parser_used: Optional[str] = None  # "json" | "literal_eval" | None


@dataclass(frozen=True)
class RepairIssue:
    severity: str  # "warning" | "error"
    path: str
    message: str
    value_preview: str


@dataclass
class RepairResult:
    repaired_rule: Dict[str, Any]
    actions: List[RepairAction]
    issues: List[RepairIssue]


# -----------------------------
# Public API
# -----------------------------
def repair_before_validate(rule_dict: Dict[str, Any]) -> RepairResult:
    """
    Repair pass determinista:
    - Corrige {"var": "'x'"} -> {"var":"x"}
    - Corrige operadores con sub-AST serializado como string: {"max":"[{'sub':...},0]"} -> {"max":[{"sub":...},0]}
    """
    if not isinstance(rule_dict, dict):
        raise TypeError("rule_dict debe ser un dict.")

    repaired = copy.deepcopy(rule_dict)
    actions: List[RepairAction] = []
    issues: List[RepairIssue] = []

    if "formula" in repaired:
        repaired["formula"] = _repair_ast(repaired["formula"], "formula", actions, issues)

    return RepairResult(repaired_rule=repaired, actions=actions, issues=issues)


# -----------------------------
# Core repair logic
# -----------------------------
def _repair_ast(node: Any, path: str, actions: List[RepairAction], issues: List[RepairIssue]) -> Any:
    if isinstance(node, dict):
        # 1) repair "var"
        if "var" in node:
            node = dict(node)  # no mutar in-place por seguridad
            node["var"] = _repair_var_name(node.get("var"), f"{path}.var", actions, issues)

        # 2) repair operator values that are strings containing AST
        out: Dict[str, Any] = {}
        for k, v in node.items():
            v2 = v

            if k in ALLOWED_OPS and isinstance(v, str):
                parsed, parser_used = _try_parse_string_ast(v)
                if parsed is not None:
                    actions.append(
                        RepairAction(
                            kind="parse_string_ast",
                            path=f"{path}.{k}",
                            before=_preview(v),
                            after=_preview_type(parsed),
                            parser_used=parser_used,
                        )
                    )
                    v2 = parsed
                else:
                    # looks like structure but failed parsing -> issue (if it looks like it)
                    s = v.strip()
                    if s.startswith("{") or s.startswith("["):
                        issues.append(
                            RepairIssue(
                                severity="warning",
                                path=f"{path}.{k}",
                                message="No se pudo parsear string que parece AST; se deja tal cual.",
                                value_preview=_preview(v),
                            )
                        )

            out[k] = _repair_ast(v2, f"{path}.{k}", actions, issues)

        return out

    if isinstance(node, list):
        return [_repair_ast(item, f"{path}[{i}]", actions, issues) for i, item in enumerate(node)]

    # primitives: str/int/float/bool/None
    return node


def _repair_var_name(value: Any, path: str, actions: List[RepairAction], issues: List[RepairIssue]) -> Any:
    if not isinstance(value, str):
        return value

    original = value
    s = value.strip()

    # Remove wrapping quotes repeatedly (max 3)
    for _ in range(3):
        if len(s) >= 2 and ((s[0] == s[-1] == "'") or (s[0] == s[-1] == '"')):
            s = s[1:-1].strip()
        else:
            break

    if s != original:
        actions.append(
            RepairAction(
                kind="strip_var_quotes",
                path=path,
                before=_preview(original),
                after=_preview(s),
                parser_used=None,
            )
        )

    if not s:
        issues.append(
            RepairIssue(
                severity="error",
                path=path,
                message="Nombre de variable vacío tras normalizar comillas.",
                value_preview=_preview(original),
            )
        )
        return value

    return s


def _try_parse_string_ast(s: str) -> Tuple[Optional[Any], Optional[str]]:
    """
    Intenta parsear un string que parece dict/list.
    Devuelve (parsed_obj, parser_used) o (None, None).
    """
    raw = s.strip()
    if not raw or (not raw.startswith("{") and not raw.startswith("[")):
        return None, None

    # 1) JSON
    try:
        obj = json.loads(raw)
        if isinstance(obj, (dict, list)):
            return obj, "json"
    except Exception:
        pass

    # 2) Python literal (single quotes, dict/list)
    try:
        obj = py_ast.literal_eval(raw)
        if isinstance(obj, (dict, list)):
            return obj, "literal_eval"
    except Exception:
        pass

    return None, None


def _preview(x: Any, limit: int = 200) -> str:
    try:
        txt = x if isinstance(x, str) else json.dumps(x, ensure_ascii=False)
    except Exception:
        txt = repr(x)
    txt = txt.replace("\n", "\\n")
    return (txt[: limit - 1] + "…") if len(txt) > limit else txt

