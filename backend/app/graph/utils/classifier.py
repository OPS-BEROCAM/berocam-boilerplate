from __future__ import annotations

from typing import Any, Dict, List, Optional
from enum import Enum
import json
import re

from langchain_core.messages import HumanMessage, SystemMessage

from app.services.llm import llm_dec
from app.services.langfuse import build_langchain_config
from app.graph.utils.prompt_viewer import render_prompt_for_logging
from app.graph.utils.prompt_vars import build_prompt_vars
from app.core.enums.prompt_patterns import PatronEnum, AgenteEnum
from app.utils.logger import logger
from app.graph.utils.gestion_pending import (
    PROMPT_MINI,
    _extract_json_obj,
    _question_subtype,
    _update_subtype,
)
from app.graph.utils.language_detection import (
    ChatMessage as LangChatMessage,
    DEFAULT_ALLOWED_LANGS,
    detect_requested_language_switch,
    determine_language,
    determine_lang_tag,
)
from app.graph.utils.entry_menu import (
    allowed_entry_proc_labels,
    detect_entry_choice_action,
    detect_entry_menu_request,
    detect_entry_non_operational,
    detect_entry_out_of_catalog,
    resolve_entry_action,
)


class ProcLabelEnum(str, Enum):
    APERTURA_SOCIAL = "APERTURA_SOCIAL"
    NO_INTENT_FLOW_MISMATCH = "NO_INTENT_FLOW_MISMATCH"
    CANCELAR_PROCEDIMIENTO = "CANCELAR_PROCEDIMIENTO"
    CONTRATAR = "CONTRATAR"
    MODIFICAR_CONTRATADO = "MODIFICAR_CONTRATADO"
    CANCELAR = "CANCELAR"
    COTIZACION = "COTIZACION"
    INTERES_SERVICIO = "INTERES_SERVICIO"
    HELP_REQUEST = "HELP_REQUEST"
    ACCESOS_INVITADOS = "ACCESOS_INVITADOS"
    ACCESOS_INVITADOS_CANCELAR = "ACCESOS_INVITADOS_CANCELAR"
    ACCESOS_INVITADOS_MODIFICAR = "ACCESOS_INVITADOS_MODIFICAR"
    CUOTAS_CONSULTAR = "CUOTAS_CONSULTAR"
    PREGUNTA_GENERAL = "PREGUNTA_GENERAL"
    AMBIGUO = "AMBIGUO"
    OTRO = "OTRO"


PROC_LABEL_VALUES: List[str] = [e.value for e in ProcLabelEnum]

def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        v = value.strip().lower()
        if v in {"true", "t", "1", "yes", "y", "si", "sí"}:
            return True
        if v in {"false", "f", "0", "no", "n"}:
            return False
    return bool(value)


FEATURE_KEYS = {
    # --- intent/features ---
    "lang_tag",
    "contains_greeting",
    "greeting_is_only_content",
    "greeting_evidence",
    "is_question",
    "question_type",
    "question_evidence",
    "cancel_flow_intent",
    "cancel_existing_intent",
    "cancel_existing_anchor",
    "cancel_evidence",
    "change_intent",
    "modify_existing_intent",
    "modify_existing_anchor",
    "modify_evidence",
    "hire_intent",
    "pricing_intent",
    "service_info_intent",
    "human_help_intent",
    "guest_access_intent",
    "out_of_catalog_intent",
    "intent_evidence",
    # --- pending/patch ---
    "tool_name",
    "pending_present",
    "pending_kind",
    "patch_args",
    "patch_overwrite_keys",
    "has_patch",
    "patch_evidence",
    "resolved_refs",
    "datetime_normalizations",
    "parse_errors",
    # --- reply polarity ---
    "reply_polarity",
    "reply_polarity_evidence",
}

FEATURE_BOOL_KEYS = {
    "contains_greeting",
    "greeting_is_only_content",
    "is_question",
    "cancel_flow_intent",
    "cancel_existing_intent",
    "cancel_existing_anchor",
    "change_intent",
    "modify_existing_intent",
    "modify_existing_anchor",
    "hire_intent",
    "pricing_intent",
    "service_info_intent",
    "human_help_intent",
    "guest_access_intent",
    "out_of_catalog_intent",
    "pending_present",
    "has_patch",
}

FEATURE_EVIDENCE_KEYS = {
    "greeting_evidence",
    "question_evidence",
    "cancel_evidence",
    "modify_evidence",
    "intent_evidence",
    "patch_evidence",
    "reply_polarity_evidence",
}

FEATURE_QUESTION_TYPES = {"conditional", "summary", "other"}
FEATURE_PENDING_KINDS = {"none", "pending_args", "pending_info", "ask_spec"}
FEATURE_REPLY_POLARITIES = {"yes", "no", "other"}
REPLY_POLARITY_STAGES = {
    "confirm_asked",
    "cancel_asked",
    "confirm_acceptance",
    # Legacy/alt labels (if any) kept for compatibility.
    "ask_confirm",
    "ask_cancel",
    "ask_acceptance",
}

FEATURE_DEFAULTS: Dict[str, Any] = {
    "lang_tag": "es",
    "contains_greeting": False,
    "greeting_is_only_content": False,
    "greeting_evidence": "",
    "is_question": False,
    "question_type": "other",
    "question_evidence": "",
    "cancel_flow_intent": False,
    "cancel_existing_intent": False,
    "cancel_existing_anchor": False,
    "cancel_evidence": "",
    "change_intent": False,
    "modify_existing_intent": False,
    "modify_existing_anchor": False,
    "modify_evidence": "",
    "hire_intent": False,
    "pricing_intent": False,
    "service_info_intent": False,
    "human_help_intent": False,
    "guest_access_intent": False,
    "out_of_catalog_intent": False,
    "intent_evidence": "",
    "tool_name": "",
    "pending_present": False,
    "pending_kind": "none",
    "patch_args": {},
    "patch_overwrite_keys": [],
    "has_patch": False,
    "patch_evidence": "",
    "resolved_refs": {},
    "datetime_normalizations": [],
    "parse_errors": [],
    "reply_polarity": "other",
    "reply_polarity_evidence": "",
}

_NON_ALNUM_RE = re.compile(r"[^\w]+", re.UNICODE)
_WS_RE = re.compile(r"\s+")
_VIEW_RE = re.compile(r"VIEW=([A-Za-z0-9_.-]+)")

def _normalize_lang_tag(value: Any, fallback: str = "es") -> str:
    if not isinstance(value, str):
        return fallback
    v = value.strip()
    if 2 <= len(v) <= 5:
        return v
    return fallback


def _payload_lang_fallback(payload: Dict[str, Any], default: str = "es") -> str:
    """
    Selecciona fallback de idioma priorizando el idioma ya conocido del contexto.
    """
    if not isinstance(payload, dict):
        return default
    # Preferimos "language" porque viene del llm_ctx ("uil"), es decir, del turno previo.
    for key in ("language", "lang_tag"):
        val = payload.get(key)
        if isinstance(val, str) and 2 <= len(val.strip()) <= 5:
            return val.strip()
    return default


def _canon_text(text: str) -> str:
    s = (text or "").lower()
    s = _NON_ALNUM_RE.sub(" ", s)
    s = _WS_RE.sub(" ", s).strip()
    return s


def _derive_answer(last_user_message: str) -> str:
    msg = _canon_text(last_user_message)
    if msg in {"ok", "vale", "si", "sí", "confirmo"}:
        return "yes"
    if msg == "no":
        return "no"
    return "other"


def _truncate_evidence(value: Any) -> str:
    s = str(value or "").strip()
    if len(s) > 80:
        return s[:80]
    return s


def _normalize_str_list(value: Any) -> List[str]:
    if not isinstance(value, list):
        return []
    out: List[str] = []
    for item in value:
        if isinstance(item, str):
            s = item.strip()
            if s:
                out.append(s)
        else:
            s = str(item).strip()
            if s:
                out.append(s)
    return out


def _normalize_dict(value: Any) -> Dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _normalize_list(value: Any) -> List[Any]:
    return value if isinstance(value, list) else []


def _contains_nested_id(value: Any) -> bool:
    """Detecta si una estructura contiene algún campo id / *_id en cualquier nivel."""
    if isinstance(value, dict):
        for k, v in value.items():
            k_l = str(k).strip().lower()
            if k_l == "id" or k_l.endswith("_id"):
                return True
            if _contains_nested_id(v):
                return True
        return False
    if isinstance(value, list):
        return any(_contains_nested_id(item) for item in value)
    return False


def _extract_view_name(description: str) -> Optional[str]:
    if not isinstance(description, str):
        return None
    m = _VIEW_RE.search(description)
    if not m:
        return None
    return m.group(1) or None


def _get_tool_fields(payload: Dict[str, Any], features: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    tool_name = str(features.get("tool_name") or "").strip()
    pending_info = payload.get("pending_info") if isinstance(payload.get("pending_info"), dict) else {}
    if not tool_name:
        tool_name = str((pending_info or {}).get("tool") or "").strip()

    schema_entry = None
    pending_tool_schema = payload.get("pending_tool_schema")
    if isinstance(pending_tool_schema, dict) and pending_tool_schema.get("schema"):
        schema_entry = pending_tool_schema.get("schema")

    if schema_entry is None:
        wt = payload.get("write_tools_catalog")
        if isinstance(wt, str):
            try:
                wt = json.loads(wt)
            except Exception:
                wt = None
        if isinstance(wt, dict):
            entries = wt.get("write_tools_catalog") or []
            if isinstance(entries, list):
                for entry in entries:
                    if not isinstance(entry, dict):
                        continue
                    if str(entry.get("name") or "") == tool_name:
                        schema_entry = entry.get("schema")
                        break

    fields = {}
    if isinstance(schema_entry, dict):
        raw_fields = schema_entry.get("fields") or []
        if isinstance(raw_fields, list):
            for item in raw_fields:
                if not isinstance(item, dict):
                    continue
                name = str(item.get("name") or "").strip()
                if not name:
                    continue
                fields[name] = item
    return fields


def _compute_payload_pending_keys(payload: Dict[str, Any]) -> Dict[str, bool]:
    # Prefer schema-derived keys from pending tool definition.
    fields = _get_tool_fields(payload, {})
    if fields:
        return {k: True for k in sorted(fields.keys())}

    # Fallbacks when schema is unavailable.
    pending_info = payload.get("pending_info") if isinstance(payload.get("pending_info"), dict) else {}
    pending_info_args = pending_info.get("args") if isinstance(pending_info, dict) else {}
    if isinstance(pending_info_args, dict) and pending_info_args:
        keys = [str(k).strip() for k in pending_info_args.keys() if str(k).strip()]
        return {k: True for k in sorted(set(keys))}

    pending_args = payload.get("pending_args")
    if isinstance(pending_args, dict) and pending_args:
        keys = [str(k).strip() for k in pending_args.keys() if str(k).strip()]
        return {k: True for k in sorted(set(keys))}

    return {}


def _compute_lang_tag(
    *,
    last_user_message: str,
    history_since_cut: List[Dict[str, Any]],
    fallback: str = "en",
) -> str:
    try:
        single_msg_decision = determine_language(
            last_user_message or "",
            allowed_langs=DEFAULT_ALLOWED_LANGS,
            fallback_lang=fallback,
        )
        if not single_msg_decision.is_informative:
            return fallback

        history_msgs: List[LangChatMessage] = []
        for item in history_since_cut or []:
            if not isinstance(item, dict):
                continue
            role = str(item.get("role") or "user")
            content = str(item.get("content") or "")
            history_msgs.append(LangChatMessage(role=role, content=content))
        if not history_msgs:
            history_msgs = [LangChatMessage(role="user", content=last_user_message or "")]
        decision = determine_lang_tag(
            last_user_text=last_user_message or "",
            history=history_msgs,
            fallback_lang=fallback,
        )
        return decision.lang or fallback
    except Exception:
        logger.exception("[classifier] error computing lang_tag, using fallback")
        return fallback


def _normalize_features(raw: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
    features = dict(FEATURE_DEFAULTS)
    for key in FEATURE_KEYS:
        if key in raw:
            features[key] = raw.get(key)

    payload_lang = _normalize_lang_tag(
        payload.get("lang_tag"),
        fallback=_payload_lang_fallback(payload, default="es"),
    )
    features["lang_tag"] = payload_lang

    for key in FEATURE_BOOL_KEYS:
        features[key] = _as_bool(features.get(key))

    qtype = str(features.get("question_type") or "other").strip().lower()
    if qtype not in FEATURE_QUESTION_TYPES:
        qtype = "other"
    features["question_type"] = qtype

    for key in FEATURE_EVIDENCE_KEYS:
        features[key] = _truncate_evidence(features.get(key))

    features["tool_name"] = str(features.get("tool_name") or "").strip()

    pkind = str(features.get("pending_kind") or "none").strip().lower()
    if pkind not in FEATURE_PENDING_KINDS:
        pkind = "none"
    features["pending_kind"] = pkind

    rpol = str(features.get("reply_polarity") or "other").strip().lower()
    if rpol not in FEATURE_REPLY_POLARITIES:
        rpol = "other"
    features["reply_polarity"] = rpol

    features["patch_args"] = _normalize_dict(features.get("patch_args"))
    features["patch_overwrite_keys"] = _normalize_str_list(features.get("patch_overwrite_keys"))
    features["resolved_refs"] = _normalize_dict(features.get("resolved_refs"))
    features["datetime_normalizations"] = _normalize_list(features.get("datetime_normalizations"))
    features["parse_errors"] = _normalize_list(features.get("parse_errors"))

    return features


def validate_features(features: Dict[str, Any], payload: Optional[Dict[str, Any]] = None) -> List[str]:
    issues: List[str] = []
    missing = FEATURE_KEYS - set(features.keys())
    extra = set(features.keys()) - FEATURE_KEYS
    for key in sorted(missing):
        issues.append(f"missing_key:{key}")
    for key in sorted(extra):
        issues.append(f"extra_key:{key}")

    for key in FEATURE_BOOL_KEYS:
        if not isinstance(features.get(key), bool):
            issues.append(f"non_bool:{key}")

    lang_tag = features.get("lang_tag") or ""
    if not isinstance(lang_tag, str) or not (2 <= len(lang_tag.strip()) <= 5):
        issues.append("invalid_lang_tag")

    if features.get("greeting_is_only_content"):
        if not features.get("contains_greeting"):
            issues.append("greeting_is_only_content_without_contains_greeting")
        if features.get("is_question"):
            issues.append("greeting_is_only_content_with_question")
        intent_flags = [
            "cancel_flow_intent",
            "cancel_existing_intent",
            "change_intent",
            "modify_existing_intent",
            "hire_intent",
            "pricing_intent",
            "service_info_intent",
            "human_help_intent",
            "guest_access_intent",
            "out_of_catalog_intent",
        ]
        if any(features.get(k) for k in intent_flags):
            issues.append("greeting_is_only_content_with_intent_flags")

    if features.get("cancel_flow_intent") and features.get("cancel_existing_intent"):
        issues.append("cancel_flow_and_existing_both_true")
    if features.get("cancel_existing_intent") and not features.get("cancel_existing_anchor"):
        issues.append("cancel_existing_without_anchor")
    if features.get("modify_existing_intent") and not features.get("modify_existing_anchor"):
        issues.append("modify_existing_without_anchor")

    if not features.get("is_question") and features.get("question_type") != "other":
        issues.append("question_type_not_other_when_is_question_false")

    if features.get("contains_greeting") and not features.get("greeting_evidence"):
        issues.append("missing_greeting_evidence")
    if features.get("is_question") and not features.get("question_evidence"):
        issues.append("missing_question_evidence")
    if (features.get("cancel_flow_intent") or features.get("cancel_existing_intent")) and not features.get("cancel_evidence"):
        issues.append("missing_cancel_evidence")
    if features.get("modify_existing_intent") and not features.get("modify_evidence"):
        issues.append("missing_modify_evidence")

    if features.get("pending_kind") not in FEATURE_PENDING_KINDS:
        issues.append("invalid_pending_kind")

    reply_polarity = str(features.get("reply_polarity") or "other").strip().lower()
    if reply_polarity not in FEATURE_REPLY_POLARITIES:
        issues.append("invalid_reply_polarity")
    else:
        if reply_polarity in {"yes", "no"} and not (features.get("reply_polarity_evidence") or ""):
            issues.append("missing_reply_polarity_evidence")

    stage = ""
    if isinstance(payload, dict):
        stage = str(payload.get("stage") or "").strip()
        if not stage:
            pending_info = payload.get("pending_info")
            if isinstance(pending_info, dict):
                stage = str(pending_info.get("stage") or "").strip()

    if stage not in REPLY_POLARITY_STAGES and reply_polarity != "other":
        issues.append("reply_polarity_without_pending_stage")

    if features.get("greeting_is_only_content") and reply_polarity != "other":
        issues.append("reply_polarity_with_greeting_only")

    pending_keys_map: Dict[str, Any] = {}
    if isinstance(payload, dict):
        raw_pending_keys = payload.get("pending_keys")
        if isinstance(raw_pending_keys, dict):
            pending_keys_map = raw_pending_keys
        else:
            pending_keys_map = _compute_payload_pending_keys(payload)
    pending_keys = set(str(k).strip() for k in pending_keys_map.keys() if str(k).strip())
    patch_args = features.get("patch_args") if isinstance(features.get("patch_args"), dict) else {}
    patch_overwrite_keys = features.get("patch_overwrite_keys") if isinstance(features.get("patch_overwrite_keys"), list) else []

    has_patch = bool(features.get("has_patch"))
    if has_patch != (patch_args != {}):
        issues.append("has_patch_mismatch")

    def _is_key_within_pending(key: str) -> bool:
        k = str(key or "").strip()
        if not k:
            return False
        if k in pending_keys:
            return True
        # Permite rutas con notación dotted si su raíz pertenece a pending_keys.
        root = k.split(".", 1)[0]
        return root in pending_keys

    if pending_keys:
        if any(not _is_key_within_pending(k) for k in patch_args.keys()):
            issues.append("patch_args_keys_outside_pending_keys")
        if any(not _is_key_within_pending(k) for k in patch_overwrite_keys):
            issues.append("patch_overwrite_keys_outside_pending_keys")

    resolved_refs = features.get("resolved_refs") if isinstance(features.get("resolved_refs"), dict) else {}
    if set(resolved_refs.keys()) - set(patch_args.keys()):
        issues.append("resolved_refs_keys_outside_patch_args")

    tool_fields = _get_tool_fields(payload or {}, features)
    id_fields: Dict[str, Dict[str, Any]] = {}
    for fname, meta in tool_fields.items():
        ftype = str(meta.get("type") or "")
        if "id" in ftype.lower():
            id_fields[fname] = meta

    # `resolved_refs` can include non top-level id fields in estructuras con ids anidados
    # (ej. `servicios_solicitados[].servicio_id`). Eso no debe bloquear el parche.
    for key in resolved_refs.keys():
        if key in id_fields:
            continue
        key_l = str(key).strip().lower()
        patched_value = patch_args.get(key)
        if key_l == "id" or key_l.endswith("_id") or _contains_nested_id(patched_value):
            continue
        issues.append(f"resolved_ref_not_id_field:{key}")

    for key in patch_args.keys():
        if key in id_fields:
            ref = resolved_refs.get(key)
            if not isinstance(ref, dict):
                issues.append(f"missing_resolved_ref:{key}")
                continue
            if not ref.get("id"):
                issues.append(f"resolved_ref_missing_id:{key}")
            expected_view = _extract_view_name(str(id_fields[key].get("description") or ""))
            if not expected_view:
                issues.append(f"missing_view_spec:{key}")
            else:
                source_view = str(ref.get("source_view") or "")
                if source_view != expected_view:
                    issues.append(f"resolved_ref_view_mismatch:{key}")

    for entry in features.get("datetime_normalizations") or []:
        if not isinstance(entry, dict):
            issues.append("datetime_normalizations_invalid_entry")
            break
        if not all(k in entry for k in ("field", "input_text", "output_iso", "assumptions")):
            issues.append("datetime_normalizations_missing_keys")
            break

    for entry in features.get("parse_errors") or []:
        if not isinstance(entry, dict):
            issues.append("parse_errors_invalid_entry")
            break
        if not all(k in entry for k in ("field", "reason")):
            issues.append("parse_errors_missing_keys")
            break

    return issues


def _build_retry_instruction(issues: List[str]) -> str:
    bullet_list = "\n".join(f"- {item}" for item in issues)
    return (
        "RETRY: Tu JSON anterior tiene errores. Corrige SOLO los campos con error para resolverlos.\n"
        "Mantén el last_user_message intacto. Devuelve SOLO JSON con las mismas claves.\n"
        "Contradicciones detectadas:\n"
        f"{bullet_list}"
    )


def _invoke_feature_extractor(
    payload: Dict[str, Any],
    prompt_context: Optional[Dict[str, Any]],
    retry_instruction: Optional[str] = None,
) -> Dict[str, Any]:
    try:
        callbacks = (prompt_context or {}).get("callbacks")
        trace_metadata = dict((prompt_context or {}).get("trace_metadata") or {})
        invoke_config = build_langchain_config(
            callbacks=callbacks,
            metadata={
                **trace_metadata,
                "node": "classifier",
            },
            auto_langfuse=not callbacks,
        )
        if prompt_context and prompt_context.get("db"):
            vars_prompt = build_prompt_vars(
                db=prompt_context["db"],
                patron=PatronEnum.BASIC_DUAL_AGENT,
                agente=AgenteEnum.CLASIFICADOR,
                empresa_id=prompt_context.get("empresa_id"),
                locale="",
                chat_mode=prompt_context.get("chat_mode"),
                tools_catalog_text=prompt_context.get("tools_catalog_text") or "",
                business_catalog_text=prompt_context.get("business_catalog_text") or "",
                llm_ctx_text=prompt_context.get("llm_ctx_text") or "",
                summary_text=prompt_context.get("summary_text") or "",
                cache_ttl_seconds=86400,
                procedimiento="base",
                sys_injected=None,
                trace_id=prompt_context.get("trace_id"),
            )
            for key in (
                "system_core",
                "tools_catalog_block",
                "knowledge_block",
                "llm_ctx_block",
                "style_block",
                "tactical_block",
                "render_block",
                "reinforce_block",
            ):
                vars_prompt.setdefault(key, "")

            messages: List[Any] = []
            if retry_instruction:
                messages.append(SystemMessage(content=retry_instruction))
            messages.append(
                HumanMessage(content=f"Contexto JSON:\n{json.dumps(payload, ensure_ascii=False)}")
            )
            formatted = PROMPT_MINI.format_messages(messages=messages, **vars_prompt)
            mini_resp = llm_dec.invoke(formatted, config=invoke_config)
        else:
            fallback_prompt = f"Contexto JSON:\n{json.dumps(payload, ensure_ascii=False)}"
            if retry_instruction:
                fallback_prompt = retry_instruction + "\n\n" + fallback_prompt
            mini_resp = llm_dec.invoke(fallback_prompt, config=invoke_config)
        content = getattr(mini_resp, "content", "") or ""
        logger.info(
            "[classifier] raw_output %s",
            content,
            extra={"topic": "classifier_raw", "pretty": False},
        )
        return _extract_json_obj(content)
    except Exception:
        logger.exception("[classifier] error invoking feature extractor")
        return {}


def extract_features_with_retry(
    payload: Dict[str, Any],
    *,
    prompt_context: Optional[Dict[str, Any]],
    max_attempts: int = 2,
) -> Dict[str, Any]:
    issues: List[str] = []
    features: Dict[str, Any] = dict(FEATURE_DEFAULTS)
    retry_instruction: Optional[str] = None

    for attempt in range(1, max_attempts + 1):
        logger.info(
            "[classifier] feature_extractor attempt=%s",
            attempt,
            extra={"topic": "classifier_feature_retry"},
        )
        raw = _invoke_feature_extractor(payload, prompt_context, retry_instruction=retry_instruction)
        features = _normalize_features(raw or {}, payload)
        issues = validate_features(features, payload=payload)
        if not issues:
            return features
        logger.warning(
            "[classifier] feature_extractor contradictions attempt=%s issues=%s",
            attempt,
            issues,
            extra={"topic": "classifier_feature_retry"},
        )
        retry_instruction = _build_retry_instruction(issues)

    logger.warning(
        "[classifier] feature_extractor failed after %s attempts, returning last features",
        max_attempts,
        extra={"topic": "classifier_feature_retry"},
    )
    return features


def compose_runtime_contract(
    *,
    payload: Dict[str, Any],
    features: Dict[str, Any],
    stage: str,
    pending_args: Dict[str, Any],
    ask_spec: Optional[str],
) -> Dict[str, Any]:
    lang_tag = _normalize_lang_tag(
        payload.get("lang_tag"),
        fallback=_payload_lang_fallback(payload, default="es"),
    )

    cancel_intent = bool(features.get("cancel_flow_intent"))
    change_intent = bool(features.get("change_intent"))
    has_greeting = bool(features.get("contains_greeting"))
    apertura_social = bool(features.get("greeting_is_only_content"))
    human_help_intent = bool(features.get("human_help_intent"))

    is_question = bool(features.get("is_question"))
    question_type = features.get("question_type") if is_question else "other"
    condition_text = ""

    stage = str(payload.get("stage") or "").strip()
    if not stage:
        pending_info = payload.get("pending_info")
        if isinstance(pending_info, dict):
            stage = str(pending_info.get("stage") or "").strip()

    if stage in REPLY_POLARITY_STAGES:
        answer = str(features.get("reply_polarity") or "other").strip().lower()
        if answer not in FEATURE_REPLY_POLARITIES:
            answer = "other"
    else:
        answer = "other"

    # Hard fallback for short explicit confirmations/cancellations.
    derived_answer = _derive_answer(str(payload.get("last_user_message") or ""))
    if (
        stage in REPLY_POLARITY_STAGES
        and answer == "other"
        and derived_answer in {"yes", "no"}
    ):
        answer = derived_answer

    if apertura_social:
        answer = "other"

    pending_info = payload.get("pending_info") or {}
    pending_info_args = (
        pending_info.get("args") if isinstance(pending_info, dict) else {}
    )
    pending_base = pending_args or (pending_info_args or {})
    ask_present = bool(ask_spec)
    slot_fill = bool(pending_base) or ask_present

    no_oper_intent = not (
        features.get("cancel_flow_intent")
        or features.get("cancel_existing_intent")
        or features.get("change_intent")
        or features.get("modify_existing_intent")
        or features.get("hire_intent")
        or features.get("pricing_intent")
        or features.get("service_info_intent")
        or human_help_intent
        or features.get("guest_access_intent")
        or is_question
    )

    proc_label = ProcLabelEnum.AMBIGUO.value
    if apertura_social:
        proc_label = ProcLabelEnum.APERTURA_SOCIAL.value
    elif human_help_intent:
        proc_label = ProcLabelEnum.HELP_REQUEST.value
    elif features.get("guest_access_intent") or "acceso" in (payload.get("last_user_message") or "").lower() or "pase" in (payload.get("last_user_message") or "").lower():
        msg = (payload.get("last_user_message") or "").lower()
        if "eliminar" in msg or "cancel" in msg or features.get("cancel_existing_intent"):
            proc_label = ProcLabelEnum.ACCESOS_INVITADOS_CANCELAR.value
        elif "modificar" in msg or "actualizar" in msg or features.get("modify_existing_intent") or features.get("change_intent"):
            proc_label = ProcLabelEnum.ACCESOS_INVITADOS_MODIFICAR.value
        else:
            proc_label = ProcLabelEnum.ACCESOS_INVITADOS.value
    elif "cuota" in (payload.get("last_user_message") or "").lower():
        proc_label = ProcLabelEnum.CUOTAS_CONSULTAR.value
    elif features.get("cancel_existing_intent"):
        proc_label = ProcLabelEnum.CANCELAR.value
        cancel_intent = False
    elif features.get("cancel_flow_intent"):
        proc_label = ProcLabelEnum.CANCELAR_PROCEDIMIENTO.value
    elif features.get("modify_existing_intent"):
        proc_label = ProcLabelEnum.MODIFICAR_CONTRATADO.value
    elif features.get("hire_intent"):
        proc_label = ProcLabelEnum.CONTRATAR.value
    elif features.get("pricing_intent"):
        proc_label = ProcLabelEnum.COTIZACION.value
    elif features.get("service_info_intent"):
        proc_label = ProcLabelEnum.INTERES_SERVICIO.value
    elif is_question:
        proc_label = ProcLabelEnum.PREGUNTA_GENERAL.value
    elif no_oper_intent and payload.get("main_flow") != payload.get("main_flow_candidate"):
        proc_label = ProcLabelEnum.NO_INTENT_FLOW_MISMATCH.value
    elif features.get("out_of_catalog_intent"):
        proc_label = ProcLabelEnum.OTRO.value
    else:
        proc_label = ProcLabelEnum.AMBIGUO.value

    pending_direct_reply = (
        stage in REPLY_POLARITY_STAGES
        and answer in {"yes", "no"}
        and not is_question
        and not change_intent
        and not bool(features.get("has_patch"))
    )

    base_intent = "OTHER"
    if proc_label == ProcLabelEnum.HELP_REQUEST.value:
        base_intent = "HELP_REQUEST"
    elif pending_direct_reply:
        base_intent = "YES" if answer == "yes" else "NO"
    elif proc_label == ProcLabelEnum.CANCELAR.value or cancel_intent:
        base_intent = "CANCEL"
    elif change_intent:
        base_intent = "CHANGE_INTENT"
    elif (
        slot_fill
        and bool(features.get("has_patch"))
        and not cancel_intent
        and not change_intent
        and not is_question
    ):
        base_intent = "UPDATE"
    elif answer == "yes":
        base_intent = "YES"
    elif answer == "no":
        base_intent = "NO"
    elif is_question:
        base_intent = "QUESTION"

    updated_args = features.get("patch_args") if isinstance(features.get("patch_args"), dict) else {}
    overwrite_keys = (
        features.get("patch_overwrite_keys")
        if isinstance(features.get("patch_overwrite_keys"), list)
        else []
    )
    has_updates = bool(features.get("has_patch"))

    # If user only confirms/cancels, do not reinterpret it as argument changes.
    if (
        stage in REPLY_POLARITY_STAGES
        and answer in {"yes", "no"}
        and derived_answer in {"yes", "no"}
    ):
        updated_args = {}
        overwrite_keys = []
        has_updates = False

    pending_present = bool(features.get("pending_present"))
    if not pending_present or not has_updates:
        update_type = "none"
    else:
        update_type = "partial"

    intent_evidence = ""
    if proc_label == ProcLabelEnum.APERTURA_SOCIAL.value:
        intent_evidence = features.get("greeting_evidence") or ""
    elif proc_label == ProcLabelEnum.CANCELAR.value:
        intent_evidence = features.get("cancel_evidence") or ""
    elif proc_label == ProcLabelEnum.MODIFICAR_CONTRATADO.value:
        intent_evidence = features.get("modify_evidence") or ""
    elif proc_label == ProcLabelEnum.PREGUNTA_GENERAL.value:
        intent_evidence = features.get("question_evidence") or ""
    else:
        intent_evidence = features.get("intent_evidence") or ""
    intent_evidence = _truncate_evidence(intent_evidence)

    subtype = None
    if base_intent == "QUESTION":
        subtype = _question_subtype(stage, question_type)
    elif base_intent == "UPDATE":
        #subtype = _update_subtype(update_type)
        subtype = None

    if proc_label not in PROC_LABEL_VALUES:
        proc_label = ProcLabelEnum.OTRO.value

    # Campos para menú guiado inicial (fase híbrida).
    # Prioridad: con pending activo no se interpreta menú/entrada.
    last_user_message = str(payload.get("last_user_message") or "")
    enabled_function_codes = payload.get("enabled_function_codes") or []
    pending_active = bool(pending_info)
    entry_force_menu = False
    entry_menu_request = False
    if pending_active:
        entry_choice = ""
        entry_action = ""
        entry_out_of_catalog = False
        entry_non_operational = False
    else:
        entry_choice, entry_action = detect_entry_choice_action(
            last_user_message,
            enabled_function_codes,
        )
        entry_action = resolve_entry_action(entry_choice, entry_action, enabled_function_codes)
        entry_menu_request = detect_entry_menu_request(last_user_message)
        entry_out_of_catalog = bool(features.get("out_of_catalog_intent")) or detect_entry_out_of_catalog(
            last_user_message
        )
        entry_non_operational = (
            detect_entry_non_operational(last_user_message)
            or (no_oper_intent and not entry_out_of_catalog and not entry_action)
        )

    entry_flow_active = (
        str(payload.get("main_flow") or "").strip() in {"determinar:procedimiento", "definir:procedimiento"}
        or str(payload.get("main_flow_candidate") or "").strip() in {"determinar:procedimiento", "definir:procedimiento"}
    )
    if (
        entry_flow_active
        and not pending_active
        and not entry_choice
        and not entry_action
        and (
            entry_menu_request
            or
            entry_out_of_catalog
            or entry_non_operational
            or proc_label == ProcLabelEnum.AMBIGUO.value
            or proc_label == ProcLabelEnum.OTRO.value
            or proc_label in {
                label
                for label in allowed_entry_proc_labels(enabled_function_codes)
                if label != ProcLabelEnum.PREGUNTA_GENERAL.value
            }
        )
    ):
        entry_force_menu = True

    return {
        "cancel_intent": cancel_intent,
        "change_intent": change_intent,
        "answer": answer,
        "question_type": question_type,
        "update_type": update_type,
        "condition_text": condition_text,
        "updated_args": updated_args,
        "overwrite_keys": overwrite_keys,
        "has_updates": has_updates,
        "base_intent": base_intent,
        "subtype": subtype,
        "lang_tag": lang_tag,
        "has_greeting": has_greeting,
        "apertura_social": apertura_social,
        "proc_label": proc_label,
        "intent_evidence": intent_evidence,
        "entry_choice": entry_choice,
        "entry_action": entry_action,
        "entry_out_of_catalog": entry_out_of_catalog,
        "entry_non_operational": entry_non_operational,
        "entry_force_menu": entry_force_menu,
    }


def classify_last_message(
    *,
    stage: str,
    llm_ctx: Dict[str, Any],
    history_since_cut: List[Dict[str, Any]],
    pending_args: Dict[str, Any],
    ask_spec: Optional[str],
    last_user_message: str,
    pending_tool_schema: Optional[Dict[str, Any]] = None,
    write_tools_catalog: Optional[Dict[str, Any]] = None,
    prompt_context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    previous_lang = _normalize_lang_tag((llm_ctx or {}).get("uil"), fallback="es")
    requested_lang = detect_requested_language_switch(
        last_user_message,
        allowed_langs=DEFAULT_ALLOWED_LANGS,
    )
    lang_tag = requested_lang or _compute_lang_tag(
        last_user_message=last_user_message,
        history_since_cut=history_since_cut,
        fallback=previous_lang,
    )
    llm_ctx["uil"] = lang_tag
    payload = {
        "last_user_message": last_user_message,
        "lang_tag": lang_tag,
        "main_flow": llm_ctx.get("main_flow"),
        "main_flow_candidate": llm_ctx.get("main_flow_candidate"),
        "enabled_function_codes": llm_ctx.get("enabled_function_codes") or [],
        "pending_info": llm_ctx.get("pending_info"),
        "pending_args": pending_args or {},
        "ask_spec": ask_spec or "",
        "views": llm_ctx.get("views") or {},
        "language": llm_ctx.get("uil") or "es",
        "history_since_cut": history_since_cut,
        "stage": stage,
        "last_user_turn": llm_ctx.get("last_user_turn") or "",
    }
    if pending_tool_schema:
        payload["pending_tool_schema"] = pending_tool_schema
    if write_tools_catalog:
        payload["write_tools_catalog"] = write_tools_catalog
    else:
        payload["write_tools_catalog"] = {"write_tools_catalog": []}
    payload["pending_keys"] = _compute_payload_pending_keys(payload)

    features = extract_features_with_retry(
        payload,
        prompt_context=prompt_context,
        max_attempts=2,
    )

    return compose_runtime_contract(
        payload=payload,
        features=features,
        stage=stage,
        pending_args=pending_args,
        ask_spec=ask_spec,
    )
