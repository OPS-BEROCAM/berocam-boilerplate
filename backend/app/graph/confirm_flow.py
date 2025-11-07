# confirm_flow.py
# -----------------------------------------------------------------------------
# Helpers para gestionar confirmaciones de herramientas de ESCRITURA (write):
# - Flags booleanos en state["flags"]
# - Propuesta pendiente en state["refs"]["pending_info"]
# Se integra con tu pipeline: strip (filtra) → tools → post_tools_update → LLM
# -----------------------------------------------------------------------------

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from dataclasses import dataclass
from pydantic import ValidationError    
 
from app.graph.flags import canon

# ========== refs["pending_info"] ==========
# Estructura esperada:
# {
#   "stage": "collecting" | "confirm",
#   "tool":  "<tool_name>",
#   "args":  {...},
#   "missing": ["campo", ...],       # solo en collecting
#   "ask_spec": [{...}],             # opcional, para el LLM
#   "summary": "texto",              # opcional, para UX
#   "note": "mensaje validación",    # opcional (errores pydantic)
#   "ts": "2025-09-11T10:00:00+00:00"
# }


def ensure_state_basics(state: Dict) -> None:
    state.setdefault("refs", {})
    state.setdefault("flags", [])

def get_pending(state: Dict) -> Optional[Dict[str, Any]]:
    ensure_state_basics(state)
    return state["refs"].get("pending_info")

def set_pending_collecting(state: Dict, tool: str, args: Dict[str, Any],
                           missing: List[str], summary: Optional[str] = None,reason="INTENT=desconocida | OBJECT=- | REASON=-") -> None:
    ensure_state_basics(state)
    state["refs"]["pending_info"] = {
        "stage": "collecting",
        "tool": tool,
        "args": canon(args),
        "ask_spec": list(missing),
        "why":reason,
        "ts": datetime.now(timezone.utc).isoformat(),
        **({"summary": summary} if summary else {}),
    }

def set_pending_confirm(state: Dict, tool: str, args: Dict[str, Any],
                        summary: Optional[str] = None,reason="INTENT=desconocida | OBJECT=- | REASON=-") -> None:
    ensure_state_basics(state)
    state["refs"]["pending_info"] = {
        "stage": "confirm",
        "tool": tool,
        "args": canon(args),
        "why": reason ,
        "ts": datetime.now(timezone.utc).isoformat(),
        **({"summary": summary} if summary else {}),
    }
    

def clear_pending(state: Dict) -> None:
    if "refs" in state and "pending_info" in state["refs"]:
        del state["refs"]["pending_info"]

# ========== Detección de tools WRITE por tags ==========
def is_write_tool(tool_obj: Any) -> bool:
    """
    Devuelve True si la tool requiere confirmación:
    Convención: tag 'write' o metadata {'write': True}.
    """
    tags = set(str(t).lower() for t in (getattr(tool_obj, "tags", []) or []))
    meta = getattr(tool_obj, "metadata", {}) or {}
    return "write" in tags or bool(meta.get("write", False))

# ========== Detección de tools que requieren confirmación ==========
def is_confirmed(tool_obj: Any) -> bool:
    """
    Devuelve True si la tool requiere confirmación:
    Convención: tag 'write' o metadata {'write': True}.
    """
    tags = set(str(t).lower() for t in (getattr(tool_obj, "tags", []) or []))
    meta = getattr(tool_obj, "metadata", {}) or {}

    return meta.get("confirmation", "None")

# ========== Lectura de schema / metadatos (Pydantic v2/v1) ==========
def tool_args_schema(tool_obj: Any):
    """Extrae la clase Pydantic de argumentos (si existe)."""
    return getattr(tool_obj, "args_schema", None)

def _schema_json(schema_cls: Any) -> Dict[str, Any]:
    """JSON Schema de la clase de Pydantic (v2 o v1)."""
    try:
        return schema_cls.model_json_schema()  # v2
    except AttributeError:
        return schema_cls.schema()             # v1

def _get_by_path(root: Any, path: str) -> Any:
    """Acceso sencillo por ruta 'a.b.c' en dicts anidados."""
    cur = root
    for part in path.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return None
    return cur

def extract_field_meta(schema_cls: Any) -> Dict[str, Dict[str, Any]]:
    """
    Metadatos por campo desde el JSON Schema:
      { field: {title, description, required, enum, examples, extras{ask,autofill,choices_ref,...}} }
    """
    if not schema_cls:
        return {}
    js = _schema_json(schema_cls)
    props = js.get("properties", {})
    required = set(js.get("required", []) or [])
    meta: Dict[str, Dict[str, Any]] = {}
    for fname, spec in props.items():
        extras = {}
        for k, v in spec.items():
            if k in {"ask","autofill","choices_ref","choice_id","choice_label","label","format","summary","optional"}:
                extras[k] = v
            elif k.startswith("x-") and k[2:] in {"ask","autofill","choices_ref","choice_id","choice_label","label","format","summary","optional"}:
                extras[k[2:]] = v
        meta[fname] = {
            "title": spec.get("title") or fname,
            "description": spec.get("description"),
            "required": fname in required,
            "extras": extras,
            "enum": spec.get("enum"),
            "examples": spec.get("examples") or spec.get("example"),
        }
    model_extras = js.get("json_schema_extra") or js.get("x-json_schema_extra") or {}
    meta["_model"] = {"extras": model_extras}
    return meta

# ========== Autofill genérico a partir de metadatos ==========
def autofill_args_from_meta(tool_obj: Any, args: Dict[str, Any], state: Dict) -> Dict[str, Any]:
    """
    Rellena campos ausentes con rutas declaradas en 'autofill' del schema.
    No sobrescribe valores ya presentes.
    """
    out = {**(args or {})}
    # schema_cls = tool_args_schema(tool_obj)
    # fields = extract_field_meta(schema_cls)
    # for fname, info in fields.items():
    #     if fname == "_model": 
    #         continue
    #     if fname in out and out[fname] is not None:
    #         continue
    #     autofill_path = info["extras"].get("autofill")
    #     if autofill_path:
    #         val = _get_by_path(state, autofill_path)
    #         if val is not None:
    #             out[fname] = val
    return canon(out)

# ========== Validación unificada (incluye reglas de negocio) ==========
@dataclass
class ValidationOutcome:
    ok: bool
    reason: str                 # "ok" | "missing" | "business_rule" | "invalid"
    missing: List[str]
    suggest_fields: List[str]
    args_norm: Dict[str, Any]
    message: Optional[str] = None  # texto del ValidationError, si aplica

def validate_args_unified(tool_obj: Any, args: Dict[str, Any], state: Dict) -> ValidationOutcome:
    """
    Valida argumentos de una tool con Pydantic (v2 preferente, v1 fallback).
    Clasifica errores en:
      - missing: faltan requeridos
      - invalid: errores de campo (tipos, formatos, @field_validator)
      - business_rule: errores sin 'loc' clara o __root__ (@model_validator / validaciones de modelo)
    Genera una lista unificada de campos a pedir (suggest_fields): missing + invalid;
    si no hubiera ninguno, propone vacíos candidatos.
    """
    out = {**(args or {})}
    filled = canon(out)
    schema = tool_args_schema(tool_obj)
    if not schema:
        return ValidationOutcome(True, "ok", [], [], canon(filled))

    # Inyecta refs si tu modelo los admite (o los ignorará si Extra.allow)
    refs = state.get("refs") or {}
    filled["refs"] = refs

    # ---------- Pydantic v2 (preferente) ----------
    try:
        obj = schema.model_validate(filled)  # type: ignore[attr-defined]
        # OK -> salida normalizada con model_dump (v2)
        return ValidationOutcome(True, "ok", [], [], obj.model_dump())  # type: ignore[attr-defined]
    except ValidationError as e:
        # Procesar errores v2
        errs = e.errors()
        missing: List[str] = []
        invalid_fields: List[str] = []
        for err in errs:
            t = (err.get("type") or "").lower()
            msg = (err.get("msg") or "")
            loc_tup = err.get("loc")
            loc = ".".join(map(str, loc_tup)) if loc_tup else ""
            if "missing" in t or "field required" in msg.lower():
                if loc:
                    missing.append(loc)
            else:
                if loc:
                    invalid_fields.append(loc)

        is_business = any(not er.get("loc") or er.get("loc") == ("__root__",) for er in errs)
        message = "; ".join(filter(None, [(er.get("msg") or "").strip() for er in errs])) or None

        fields_meta = extract_field_meta(schema)
        empty_candidates = [
            f for f in fields_meta.keys()
            if f != "_model" and (filled.get(f) in (None, "", []))
        ]

        # Lista unificada (missing + invalid) o vacíos si ninguno
        unified = sorted(set(missing + invalid_fields)) or empty_candidates

        # Prioridad de la razón principal
        reason = "missing" if missing else ("business_rule" if is_business else "invalid")

        return ValidationOutcome(False, reason, sorted(set(missing)), unified, canon(filled), message)

    except AttributeError:
        # ---------- Fallback Pydantic v1 ----------
        try:
            obj = schema(**filled)  # v1
            args_dump = obj.dict() if hasattr(obj, "dict") else getattr(obj, "model_dump")()
            return ValidationOutcome(True, "ok", [], [], args_dump)
        except ValidationError as e:
            # Procesar errores v1 con la misma lógica
            errs = e.errors()
            missing: List[str] = []
            invalid_fields: List[str] = []
            for err in errs:
                t = (err.get("type") or "").lower()
                msg = (err.get("msg") or "")
                loc_tup = err.get("loc")
                loc = ".".join(map(str, loc_tup)) if loc_tup else ""
                if "missing" in t or "field required" in msg.lower():
                    if loc:
                        missing.append(loc)
                else:
                    if loc:
                        invalid_fields.append(loc)

            is_business = any(not er.get("loc") or er.get("loc") == ("__root__",) for er in errs)
            message = "; ".join(filter(None, [(er.get("msg") or "").strip() for er in errs])) or None

            fields_meta = extract_field_meta(schema)
            empty_candidates = [
                f for f in fields_meta.keys()
                if f != "_model" and (filled.get(f) in (None, "", []))
            ]

            unified = sorted(set(missing + invalid_fields)) or empty_candidates
            reason = "missing" if missing else ("business_rule" if is_business else "invalid")

            return ValidationOutcome(False, reason, sorted(set(missing)), unified, canon(filled), message)

    

# ========== Ask-spec y resumen (genérico, por metadatos) ==========
from typing import Any, Dict, List, Union
from dataclasses import is_dataclass

def build_ask_spec_from_schema(
    tool_obj: Any,
    fields_or_outcome: Union[List[str], "ValidationOutcome"],
    state: Dict
) -> List[Dict[str, Any]]:
    """
    Genera especificación de preguntas para los campos indicados o derivados de un ValidationOutcome:
      [{field, label, ask, format, choices?}] usando metadatos del schema.

    Admite:
      - lista de campos -> comportamiento original
      - ValidationOutcome -> unifica missing/invalid/business_rule en una sola lista
    """
    schema_cls = tool_args_schema(tool_obj)
    fields_meta = extract_field_meta(schema_cls)
    spec: List[Dict[str, Any]] = []

    # ---- Detección automática de ValidationOutcome ----
    if is_dataclass(fields_or_outcome) and getattr(fields_or_outcome, "reason", None):
        outcome = fields_or_outcome
        fields_to_ask: List[str] = []
        seen = set()

        def push(xs):
            for x in xs or []:
                if x and x not in seen:
                    fields_to_ask.append(x)
                    seen.add(x)

        # a) missing primero
        push(outcome.missing)
        # b) luego invalid (suggest_fields)
        push(outcome.suggest_fields)

        # c) si business_rule y aún vacío → busca vacíos o grupos dependientes
        if outcome.reason == "business_rule" and not fields_to_ask:
            empty = [
                f for f in fields_meta.keys()
                if f != "_model" and (outcome.args_norm.get(f) in (None, "", []))
            ]
            push(empty)

        fields_to_ask = sorted(fields_to_ask)
    else:
        # Caso original: se le pasa directamente una lista de campos
        fields_to_ask = fields_or_outcome

    # ---- Construcción de la ask-spec ----
    for fname in fields_to_ask:
        fmeta = fields_meta.get(fname, {})
        title = fmeta.get("title") or fname
        extras = fmeta.get("extras", {})

        item: Dict[str, Any] = {
            "field": fname,
            "label": extras.get("label") or title,
            "ask": extras.get("ask") or f"¿{title}?",
            "format": extras.get("format"),  # date, time, email, uuid...
        }

        # enum estático
        enum_vals = fmeta.get("enum")
        if enum_vals:
            item["choices"] = [{"id": str(v), "label": str(v)} for v in enum_vals[:8]]

        # choices dinámicos
        cref = extras.get("choices_ref")
        if cref:
            arr = _get_by_path(state, cref)
            if isinstance(arr, list) and arr:
                id_key = extras.get("choice_id", "id")
                lbl_key = extras.get("choice_label") or "label"
                choices = []
                for o in arr[:8]:
                    if isinstance(o, dict):
                        cid = o.get(id_key)
                        lab = o.get(lbl_key) or o.get("alias") or o.get("linea") or str(o)
                        if cid is not None:
                            choices.append({"id": str(cid), "label": str(lab)})
                    else:
                        choices.append({"id": str(o), "label": str(o)})
                if choices:
                    item["choices"] = choices

        spec.append(item)

    return spec


def summarize_from_schema(tool_obj: Any, args: Dict[str, Any]) -> str:
    """
    Resumen UX:
      - Usa 'summary_template' del modelo si existe con {Label}
      - Si no, concatena campos con extras.summary=True como "Label: valor"
      - Fallback: "Ejecutar <tool> con {...}"
    """
    schema_cls = tool_args_schema(tool_obj)
    fields = extract_field_meta(schema_cls)
    model_extras = fields.get("_model", {}).get("extras", {}) or {}
    tmpl: Optional[str] = model_extras.get("summary_template")
    label_values: Dict[str, Any] = {}
    parts: List[str] = []
    for fname, fmeta in fields.items():
        if fname == "_model": 
            continue
        extras = fmeta.get("extras", {})
        label = extras.get("label") or fmeta.get("title") or fname
        val = args.get(fname)
        if val in (None, ""):
            continue
        label_values[label] = val
        if extras.get("summary") is True:
            parts.append(f"{label}: {val}")
    if tmpl:
        try:
            return tmpl.format(**label_values)
        except Exception:
            pass
    if parts:
        return " | ".join(parts)
    tool_name = getattr(tool_obj, "name", None) or tool_obj.__class__.__name__
    return f"Ejecutar {tool_name} con {args}"