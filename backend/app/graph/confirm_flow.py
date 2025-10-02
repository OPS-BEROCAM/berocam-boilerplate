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
                           missing: List[str], summary: Optional[str] = None) -> None:
    ensure_state_basics(state)
    state["refs"]["pending_info"] = {
        "stage": "collecting",
        "tool": tool,
        "args": canon(args),
        "missing": list(missing),
        "ts": datetime.now(timezone.utc).isoformat(),
        **({"summary": summary} if summary else {}),
    }

def set_pending_confirm(state: Dict, tool: str, args: Dict[str, Any],
                        summary: Optional[str] = None) -> None:
    ensure_state_basics(state)
    state["refs"]["pending_info"] = {
        "stage": "confirm",
        "tool": tool,
        "args": canon(args),
        "ts": datetime.now(timezone.utc).isoformat(),
        **({"summary": summary} if summary else {}),
    }
    print("MARCAMOS CONFIRM")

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
    1) Autofill con metadatos
    2) Valida con Pydantic (v2/v1)
    3) Distingue:
       - missing: faltan requeridos
       - business_rule: errores sin 'loc' clara o __root__ (p.ej. @model_validator)
       - invalid: errores de campo (tipos, formatos, @field_validator)
    4) Sugiere campos a pedir (missing o inválidos, o vacíos)
    """
    filled = autofill_args_from_meta(tool_obj, args, state)
    schema = tool_args_schema(tool_obj)
    if not schema:
        return ValidationOutcome(True, "ok", [], [], canon(filled))

    # ---- v2 preferente ALCHEMY----
    try:
        obj = schema.model_validate(filled)                 # type: ignore[attr-defined]
        return ValidationOutcome(True, "ok", [], [], obj.model_dump())  # type: ignore[attr-defined]
    except AttributeError:
        pass
    except ValidationError as e:
        missing: List[str] = []
        invalid_fields: List[str] = []
        for err in e.errors():
            t = (err.get("type") or "").lower()
            msg = (err.get("msg") or "")
            loc_tup = err.get("loc")
            loc = ".".join(map(str, loc_tup)) if loc_tup else ""
            if "missing" in t or "field required" in msg.lower():
                if loc: missing.append(loc)
            else:
                if loc: invalid_fields.append(loc)
        if missing:
            return ValidationOutcome(False, "missing", sorted(set(missing)), [], canon(filled))
        is_business = any(not err.get("loc") or err.get("loc")==("__root__",) for err in e.errors())
        message = "; ".join(filter(None, [(err.get("msg") or "").strip() for err in e.errors()])) or None
        fields_meta = extract_field_meta(schema)
        empty_candidates = [f for f in fields_meta.keys()
                            if f != "_model" and (filled.get(f) in (None, "", []))]
        suggest = sorted(set(invalid_fields)) or empty_candidates
        return ValidationOutcome(False, "business_rule" if is_business else "invalid",
                                 [], suggest, canon(filled), message)

    # ---- v1 ----
    try:
        obj = schema(**filled)                              # type: ignore[call-arg]
        return ValidationOutcome(True, "ok", [], [], getattr(obj, "dict")())  # type: ignore[operator]
    except ValidationError as e:
        missing: List[str] = []
        invalid_fields: List[str] = []
        for err in e.errors():
            t = (err.get("type") or "").lower()
            msg = (err.get("msg") or "")
            loc_tup = err.get("loc")
            loc = ".".join(map(str, loc_tup)) if loc_tup else ""
            if "missing" in t or "field required" in msg.lower():
                if loc: missing.append(loc)
            else:
                if loc: invalid_fields.append(loc)
        if missing:
            return ValidationOutcome(False, "missing", sorted(set(missing)), [], canon(filled))
        is_business = any(not err.get("loc") or err.get("loc")==("__root__",) for err in e.errors())
        message = "; ".join(filter(None, [(err.get("msg") or "").strip() for err in e.errors()])) or None
        fields_meta = extract_field_meta(schema)
        empty_candidates = [f for f in fields_meta.keys()
                            if f != "_model" and (filled.get(f) in (None, "", []))]
        suggest = sorted(set(invalid_fields)) or empty_candidates
        return ValidationOutcome(False, "business_rule" if is_business else "invalid",
                                 [], suggest, canon(filled), message)

# ========== Ask-spec y resumen (genérico, por metadatos) ==========
def build_ask_spec_from_schema(tool_obj: Any, fields_to_ask: List[str], state: Dict) -> List[Dict[str, Any]]:
    """
    Genera especificación de preguntas para los campos indicados:
      [{field, label, ask, format, choices?}] usando metadatos del schema.
    """
    schema_cls = tool_args_schema(tool_obj)
    fields = extract_field_meta(schema_cls)
    spec: List[Dict[str, Any]] = []
    for fname in fields_to_ask:
        fmeta = fields.get(fname, {})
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