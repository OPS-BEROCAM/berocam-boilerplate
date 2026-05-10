# confirm_flow.py
# -----------------------------------------------------------------------------
# Helpers para gestionar confirmaciones de herramientas de ESCRITURA (write):
# - Flags booleanos en state["flags"]
# - Propuesta pendiente en state["pending_info"]
# Se integra con tu pipeline: strip (filtra) → tools → post_tools_update → LLM
# -----------------------------------------------------------------------------

from datetime import datetime, timezone
from typing import Any, Dict, List, Mapping, Optional, cast
from dataclasses import dataclass
from pydantic import ValidationError    
from app.utils.logger import logger 
from app.graph.flags import canon
from app.graph.state.state_types import LGState
from app.graph.state.pending_info_helpers import PendingInfo,  set_pending_info_delta
 

def ensure_state_basics(state: Dict) -> None:
    state.setdefault("refs", {})
    state.setdefault("flags", [])

def get_pending(state: Dict) -> Optional[Dict[str, Any]]:
    """
    Devuelve la pending_info actual (top-level), o None si no existe.
    No muta el state.
    """
    pi = state.get("pending_info")
    if pi is None:
        return None
          
    return cast(PendingInfo, pi)    

def set_pending_collecting_delta(
    tool: str,
    args: Dict[str, Any],
    missing: List[str],
    summary: Optional[str] = None,
    reason: str = "INTENT=desconocida | OBJECT=- | REASON=-",
) -> Dict[str, Any]:
    """
    Crea un delta de estado que pone pending_info en stage='collecting'.
    No toca refs, no muta el state.
    """
    pi: PendingInfo = {
        "stage": "collecting",
        "tool": tool,
        "args": canon(args),   # mantengo tu normalización
        "ask_spec": "\n".join(missing),
        "why": reason,
        "ts": datetime.now(timezone.utc).isoformat(),
        # **({"summary": summary} if summary else {}),
    }
   
    return  pi


def set_pending_confirm_delta(
    tool: str,
    args: Dict[str, Any],
    summary: Optional[str] = None,
    ask_spec: Optional[str] = None,   
    reason: str = "INTENT=desconocida | OBJECT=- | REASON=-",
) -> Dict[str, Any]:
    """
    Crea un delta de estado que pone pending_info en stage='confirm_asked'.
    """
    pi: PendingInfo = {
        "stage": "confirm_asked",
        "tool": tool,
        "args": canon(args),
        "why": reason,
        "ts": datetime.now(timezone.utc).isoformat(),
        # **({"summary": summary} if summary else {}),
    }
    return  pi





def clear_pending_delta() -> Dict[str, Any]:
    """
    Devuelve un delta que borra pending_info (la pone a None).
    """
    return {"pending_info": None}


# def set_pending_collecting(state: Dict, tool: str, args: Dict[str, Any],
#                            missing: List[str], summary: Optional[str] = None,reason="INTENT=desconocida | OBJECT=- | REASON=-") -> None:
#     ensure_state_basics(state)
#     state["refs"]["pending_info"] = {
#         "stage": "collecting",
#         "tool": tool,
#         "args": canon(args),
#         "ask_spec": list(missing),
#         "why":reason,
#         "ts": datetime.now(timezone.utc).isoformat(),
#         **({"summary": summary} if summary else {}),
#     }
# def set_pending_confirm(state: Dict, tool: str, args: Dict[str, Any],
#                         summary: Optional[str] = None,reason="INTENT=desconocida | OBJECT=- | REASON=-") -> None:
#     ensure_state_basics(state)
#     state["refs"]["pending_info"] = {
#         "stage": "confirm_asked",
#         "tool": tool,
#         "args": canon(args),
#         "why": reason ,
#         "ts": datetime.now(timezone.utc).isoformat(),
#         **({"summary": summary} if summary else {}),
#     }
# def clear_pending(state: Dict) -> None:
#     if "refs" in state and "pending_info" in state["refs"]:
#         del state["refs"]["pending_info"]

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


def _lang_key_from_state(state: Dict[str, Any]) -> str:
    raw = (
        state.get("lang")
        or (state.get("refs") or {}).get("lang")
        or "es"
    )
    lang = str(raw).strip().lower().replace("_", "-")
    return lang.split("-")[0] if lang else "es"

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
            if k in {"ask","autofill","choices_ref","choice_id","choice_label","label","format","summary","optional","ask_i18n","label_i18n"}:
                extras[k] = v
            elif k.startswith("x-") and k[2:] in {"ask","autofill","choices_ref","choice_id","choice_label","label","format","summary","optional","ask_i18n","label_i18n"}:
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
    if isinstance(args, dict):
        out = dict(args)
    else:
        out = {}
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
    """
    Resultado unificado de validación de argumentos de una tool.

    Atributos:
        ok: True si la validación pasó sin errores.
        reason: Motivo principal de fallo ("ok" | "missing" | "invalid" | "business_rule").
        missing: Lista de campos requeridos no informados.
        suggest_fields: Campos a pedir o revisar (missing + inválidos o vacíos).
        args_norm: Diccionario de argumentos normalizados (JSON-safe, listo para persistir).
        message: Lista de mensajes de error detallados (uno por cada problema detectado),
                 pensada para que el LLM los interprete directamente.
    """

    ok: bool
    reason: str
    missing: List[str]
    suggest_fields: List[str]
    args_norm: Dict[str, Any]
    message: List[str]

    # --- Métodos auxiliares opcionales ---

    def is_ok(self) -> bool:
        """Devuelve True si la validación fue exitosa."""
        return self.ok

    def summary(self) -> str:
        """Devuelve un resumen textual de los errores (para logs o debugging)."""
        if self.ok:
            return "✔️ Validación correcta"
        return f"❌ {self.reason.upper()} | " + "; ".join(self.message or [])


from typing import Any, Dict, List, Optional
from pydantic import ValidationError

def validate_args_unified(tool_obj: Any, args: Dict[str, Any], state: Dict) -> ValidationOutcome:
    """
    Valida argumentos de una tool con Pydantic (v2 preferente, v1 fallback).

    Clasifica errores en:
      - missing: faltan requeridos
      - invalid: errores de campo (tipos, formatos, @field_validator)
      - business_rule: errores sin 'loc' clara o __root__ (@model_validator / validaciones de modelo)

    Devuelve:
      - ok: bool
      - reason: "ok" | "missing" | "business_rule" | "invalid"
      - missing: lista de campos requeridos que faltan
      - suggest_fields: campos a pedir o revisar (missing + inválidos o vacíos)
      - args_norm: argumentos normalizados (JSON-safe)
      - message: lista de strings con todos los errores (para el LLM)
    """

    def _build_error_list(
        errs: List[Dict[str, Any]],
        missing: List[str],
        invalid_fields: List[str],
        is_business: bool,
    ) -> List[str]:
        """Devuelve una lista de mensajes de error individuales."""
        messages: List[str] = []

        if missing:
            messages.append("Faltan campos requeridos: " + ", ".join(sorted(set(missing))))
        if invalid_fields:
            messages.append(
                "Campos con valores inválidos o formato incorrecto: " +
                ", ".join(sorted(set(invalid_fields)))
            )
        if is_business:
            messages.append("Se han detectado errores de reglas de negocio o validaciones de modelo (__root__).")

        # Detalle por campo o modelo
        for er in errs:
            loc_tup = er.get("loc")
            loc = ".".join(map(str, loc_tup)) if loc_tup else "__root__"
            msg = (er.get("msg") or "").strip()
            if msg:
                if loc == "__root__":
                    messages.append(f"(modelo): {msg}")
                else:
                    messages.append(f"{loc}: {msg}")

        return messages

    if isinstance(args, dict):
        out = dict(args)
    else:
        out = {}
    filled = canon(out)
    schema = tool_args_schema(tool_obj)
    if not schema:
        return ValidationOutcome(True, "ok", [], [], canon(filled), [])

    # Inyecta refs si tu modelo los admite (o los ignorará si Extra.allow)
    refs = state.get("refs") or {}
    filled["refs"] = refs

    # ---------- Pydantic v2 (preferente) ----------
    try:
        obj = schema.model_validate(filled)  # type: ignore[attr-defined]
        # OK -> salida normalizada con model_dump (v2)
        return ValidationOutcome(True, "ok", [], [], obj.model_dump(), [])  # type: ignore[attr-defined]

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

        is_business = any(
            not er.get("loc") or er.get("loc") == ("__root__",) for er in errs
        )

        fields_meta = extract_field_meta(schema)
        empty_candidates = [
            f for f in fields_meta.keys()
            if f != "_model" and (filled.get(f) in (None, "", []))
        ]

        unified = sorted(set(missing + invalid_fields)) or empty_candidates
        reason = "missing" if missing else ("business_rule" if is_business else "invalid")

        message_list = _build_error_list(errs, missing, invalid_fields, is_business)

        return ValidationOutcome(
            False,
            reason,
            sorted(set(missing)),
            unified,
            canon(filled),
            message_list,
        )

    except AttributeError:
        # ---------- Fallback Pydantic v1 ----------
        try:
            obj = schema(**filled)  # v1
            args_dump = obj.dict() if hasattr(obj, "dict") else getattr(obj, "model_dump")()
            return ValidationOutcome(True, "ok", [], [], args_dump, [])
        except ValidationError as e:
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

            is_business = any(
                not er.get("loc") or er.get("loc") == ("__root__",) for er in errs
            )

            fields_meta = extract_field_meta(schema)
            empty_candidates = [
                f for f in fields_meta.keys()
                if f != "_model" and (filled.get(f) in (None, "", []))
            ]

            unified = sorted(set(missing + invalid_fields)) or empty_candidates
            reason = "missing" if missing else ("business_rule" if is_business else "invalid")

            message_list = _build_error_list(errs, missing, invalid_fields, is_business)

            return ValidationOutcome(
                False,
                reason,
                sorted(set(missing)),
                unified,
                canon(filled),
                message_list,
            )

    

# ========== Ask-spec y resumen (genérico, por metadatos) ==========
from typing import Any, Dict, List, Union
from dataclasses import is_dataclass

def build_ask_spec_from_schema(
    tool_obj: Any,
    fields_or_outcome: Union[List[str], "ValidationOutcome"],
    state: Dict
) -> str:
    """
    Construye la especificación de preguntas para una herramienta.

    ENTRADA:
      - lista de campos, o
      - ValidationOutcome con missing / suggest_fields / business_rule.

    SALIDA:
      - UN ÚNICO STRING (multilínea), ideal para el LLM, con formato:
          "campo=foo | label=Foo | instrucciones=¿Foo?
           campo=bar | label=Bar | instrucciones=¿Bar?"
    """

    schema_cls = tool_args_schema(tool_obj)
    fields_meta = extract_field_meta(schema_cls)
    ask_spec_strings: List[str] = []

    # ---- Caso ValidationOutcome ----
    if is_dataclass(fields_or_outcome) and getattr(fields_or_outcome, "reason", None):
        outcome = fields_or_outcome
        fields_to_ask: List[str] = []
        seen = set()

        def push(xs):
            for x in xs or []:
                if x and x not in seen:
                    fields_to_ask.append(x)
                    seen.add(x)

        push(outcome.missing)          # primero missing
        push(outcome.suggest_fields)   # luego invalid/suggested

        # reglas de negocio sin campos → buscar vacíos
        if outcome.reason == "business_rule" and not fields_to_ask:
            empty = [
                f
                for f, meta in fields_meta.items()
                if f != "_model"
                and meta.get("required")  # solo campos requeridos
                and (outcome.args_norm.get(f) in (None, "", []))
            ]
            push(empty)

        fields_to_ask = sorted(fields_to_ask)

    # ---- Caso lista explícita ----
    else:
        fields_to_ask = fields_or_outcome  # type: ignore[assignment]

        # protección para el caso de string:
        if isinstance(fields_to_ask, str):
            fields_to_ask = [fields_to_ask]

    # ---- Construcción de cada item ----
    lang = _lang_key_from_state(state)
    for fname in fields_to_ask:
        fmeta = fields_meta.get(fname, {}) or {}
        title = fmeta.get("title") or fname
        extras = fmeta.get("extras", {}) or {}
        label_i18n = extras.get("label_i18n") or {}
        ask_i18n = extras.get("ask_i18n") or {}

        label = (
            (label_i18n.get(lang) if isinstance(label_i18n, dict) else None)
            or extras.get("label")
            or title
        )
        ask = (
            (ask_i18n.get(lang) if isinstance(ask_i18n, dict) else None)
            or extras.get("ask")
            or f"¿{title}?"
        )
        fmt = extras.get("format")

        partes = [
            f"campo={fname}",
            f"label={label}",
            f"instrucciones={ask}",
        ]

        if fmt:
            partes.append(f"formato_esperado={fmt}")

        # options enums
        enum_vals = fmeta.get("enum")
        if enum_vals:
            opciones = ", ".join(str(v) for v in enum_vals[:8])
            partes.append(f"opciones={opciones}")

        # opciones dinámicas desde state.refs.*
        cref = extras.get("choices_ref")
        if cref:
            arr = _get_by_path(state, cref)
            if isinstance(arr, list) and arr:
                labels: List[str] = []
                lbl_key = extras.get("choice_label") or "label"

                for o in arr[:8]:
                    if isinstance(o, dict):
                        lab = o.get(lbl_key) or o.get("alias") or o.get("linea") or str(o)
                        labels.append(str(lab))
                    else:
                        labels.append(str(o))

                if labels:
                    partes.append("opciones=" + ", ".join(labels))

        ask_spec_strings.append(" | ".join(partes))

    # Devolvemos un SOLO STRING, separado por saltos de línea.
    return "\n".join(ask_spec_strings)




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
