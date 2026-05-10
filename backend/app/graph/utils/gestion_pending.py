from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Set
import json
import re

from app.services.llm import llm_dec
from app.services.langfuse import build_langchain_config
from app.graph.utils.message_variants import generate_message_variant
from app.graph.utils.prompt_vars import build_prompt_vars
from app.core.enums.prompt_patterns import PatronEnum, AgenteEnum
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.messages import HumanMessage
from app.utils.logger import logger


@dataclass(frozen=True)
class PendingRule:
    stage: str
    base_intent: str
    subtype: Optional[str]
    requires_arg_change: Optional[bool]
    decision: str
    action: str
    message_type: str
    requires_response: bool
    message_template: str


PENDING_RULES: List[PendingRule] = [
    # ---------------- confirm_asked ----------------
    PendingRule("confirm_asked", "YES", None, False, "yes", "apply_write_tool", "confirm_only", False, ""),
    PendingRule("confirm_asked", "NO", None, False, "no", "apply_write_tool", "confirm_only", False, ""),
    PendingRule("confirm_asked", "QUESTION", "CLARIFY_OR_SUMMARY", False, "ask_confirm", "apply_write_tool", "answer_then_reask", True,
                "Claro, {respuesta}. ¿Quieres que lo confirme?"),
    PendingRule("confirm_asked", "QUESTION", "CONDITIONAL", True, "ask_confirm", "apply_write_tool", "condition_then_reask", False,
                "De acuerdo: si {condicion}, lo haré. ¿Confirmas?"),
    PendingRule("confirm_asked", "QUESTION", "CONDITIONAL", False, "no", "apply_write_tool", "supervisor_transfer", False,
                "No puedo garantizar esa condición. Lo he trasladado a un supervisor."),
    PendingRule("confirm_asked", "QUESTION", "DEFER", False, "no", "apply_write_tool", "defer_end", False,
                "Ok. Cuando estés disponible, vuelve a tramitar la operación."),
    PendingRule("confirm_asked", "QUESTION", "OTHER", False, "ask_confirm", "apply_write_tool", "reask_only", False,
                "No entendí bien, ¿quieres confirmar?"),
    PendingRule("confirm_asked", "UPDATE", None, True, "ask_confirm", "apply_write_tool", "recalc_then_reask", False,
                "He actualizado {cambios}. ¿Confirmas el nuevo resultado?"),
   
    PendingRule("confirm_asked", "UPDATE", "MINOR", True, "ask_confirm", "apply_write_tool", "args_updated_reask", False,
                "Perfecto, actualizo {cambios}. ¿Confirmas?"),
    PendingRule("confirm_asked", "UPDATE", "CRITICAL", True, "ask_confirm", "apply_write_tool", "recalc_then_reask", False,
                "He actualizado {cambios}. ¿Confirmas el nuevo resultado?"),
    PendingRule("confirm_asked", "UPDATE", "PARTIAL", True, "ask_confirm", "apply_write_tool", "partial_change_reask", False,
                "Cambio aplicado: {cambios}. ¿Confirmas el resto?"),
    PendingRule("confirm_asked", "CHANGE_INTENT", None, False, "ask_cancel", "apply_write_tool", "reask_cancel", True,
                "Para proceder con la {nueva_intencion} ¿cancelamos la {operacion_anterior}?"),
    PendingRule("confirm_asked", "CANCEL", None, False, "ask_cancel", "apply_write_tool", "reask_cancel", False,
                "¿Confirmas que deseas cancelar la operación?"),

    # ---------------- cancel_asked ----------------
    PendingRule("cancel_asked", "YES", None, False, "yes", "apply_write_tool", "confirm_only", False, "Explica main_flow actual y pregunta si se quiere cancelar"),
    PendingRule("cancel_asked", "NO", None, False, "no", "apply_write_tool", "confirm_only", False, ""),
    PendingRule("cancel_asked", "QUESTION", "CLARIFY_OR_SUMMARY", False, "ask_cancel", "apply_write_tool", "answer_then_reask", True,
                "Claro, {respuesta}. ¿Confirmas la cancelación?"),
    PendingRule("cancel_asked", "QUESTION", "CONDITIONAL", True, "ask_cancel", "apply_write_tool", "condition_then_reask", True,
                "He actualizado {cambios}. ¿Confirmas?"),
    PendingRule("cancel_asked", "QUESTION", "CONDITIONAL", False, "no", "apply_write_tool", "supervisor_transfer", False,
                "No puedo garantizar esa condición. Lo he trasladado a un supervisor."),
    PendingRule("cancel_asked", "QUESTION", "DEFER", False, "no", "apply_write_tool", "defer_end", False,
                "Ok. Cuando estés disponible, vuelve a tramitar la operación."),
    PendingRule("cancel_asked", "QUESTION", "OTHER", False, "ask_cancel", "apply_write_tool", "reask_only", False,
                "¿Confirmas la cancelación?"),
    PendingRule("cancel_asked", "UPDATE", None, True, "ask_confirm", "apply_write_tool", "args_updated_reask", False,
                "He actualizado {cambios}. ¿Confirmas?"),
  
    PendingRule("cancel_asked", "UPDATE", "MINOR", True, "ask_confirm", "apply_write_tool", "args_updated_reask", False,
                "He actualizado {cambios}. ¿Confirmas?"),
    PendingRule("cancel_asked", "UPDATE", "CRITICAL", True, "ask_confirm", "apply_write_tool", "recalc_then_reask", False,
                "He actualizado {cambios}. ¿Confirmas?"),
    PendingRule("cancel_asked", "UPDATE", "PARTIAL", True, "ask_confirm", "apply_write_tool", "partial_change_reask", False,
                "He actualizado {cambios}. ¿Confirmas?"),
    PendingRule("cancel_asked", "CHANGE_INTENT", None, False, "ask_cancel", "apply_write_tool", "reask_cancel", True,
                "Para proceder con la {nueva_intencion} ¿cancelamos la {operacion_anterior}?"),
    PendingRule("cancel_asked", "CANCEL", None, False, "ask_cancel", "apply_write_tool", "reask_cancel", False,
                "¿Confirmas que deseas cancelar la operación?"),

    # ---------------- collecting ----------------
    PendingRule("collecting", "QUESTION", "CLARIFY", False, "revise", "apply_write_tool", "answer_then_continue", True,
                "Claro, {respuesta}. ¿Me confirmas {campo_faltante}?"),
    PendingRule("collecting", "QUESTION", "SUMMARY", False, "revise", "apply_write_tool", "summary_then_continue", True,
                "Resumen: {resumen}. ¿Me falta {campo_faltante}?"),
    PendingRule("collecting", "QUESTION", "CONDITIONAL", True, "revise", "apply_write_tool", "condition_then_continue", False,
                "Si {condicion}, continuamos."),
    PendingRule("collecting", "QUESTION", "CONDITIONAL", False, "no", "apply_write_tool", "supervisor_transfer", False,
                "No puedo garantizar esa condición. Lo he trasladado a un supervisor."),
    PendingRule("collecting", "QUESTION", "DEFER", False, "no", "apply_write_tool", "defer_end", False,
                "Ok. Cuando estés disponible, vuelve a tramitar la operación."),
    # Si el clasificador marca QUESTION/OTHER pero detecta cambios válidos en args,
    # priorizamos persistir esos cambios en pending para no perderlos al confirmar.
    PendingRule("collecting", "QUESTION", "OTHER", True, "revise", "apply_write_tool", "partial_change_continue", False,
                ""),
    PendingRule("collecting", "QUESTION", "OTHER", False, "revise", "apply_write_tool", "reask_only", False,
                ""),
    PendingRule("collecting", "UPDATE", None, True, "revise", "apply_write_tool", "update_only", False,
                ""),

    PendingRule("collecting", "UPDATE", "MINOR", True, "revise", "apply_write_tool", "update_only", False,
                ""),
    PendingRule("collecting", "UPDATE", "CRITICAL", True, "revise", "apply_write_tool", "recalc_then_continue", False,
                ""),
    PendingRule("collecting", "UPDATE", "PARTIAL", True, "revise", "apply_write_tool", "partial_change_continue", False,
                ""),
    PendingRule("collecting", "CHANGE_INTENT", None, False, "ask_cancel", "apply_write_tool", "reask_cancel", True,
                "Para proceder con la {nueva_intencion} ¿cancelamos la {operacion_anterior}?"),
    PendingRule("collecting", "CANCEL", None, False, "ask_cancel", "apply_write_tool", "reask_cancel", False,
                "¿Confirmas que deseas cancelar?"),

    # ---------------- confirm_acceptance ----------------
    PendingRule("confirm_acceptance", "YES", None, False, "yes", "apply_write_tool", "confirm_only", False, ""),
    PendingRule("confirm_acceptance", "NO", None, False, "no", "apply_write_tool", "confirm_only", False, ""),
    PendingRule("confirm_acceptance", "QUESTION", "CLARIFY", False, "ask_acceptance", "apply_write_tool", "answer_then_reask_accept", True,
                "Claro, {respuesta}. ¿Aceptas ahora?"),
    PendingRule("confirm_acceptance", "QUESTION", "SUMMARY", False, "ask_acceptance", "apply_write_tool", "summary_then_reask_accept", True,
                "Resumen: {resumen}. ¿Aceptas ahora?"),
    PendingRule("confirm_acceptance", "QUESTION", "CONDITIONAL", True, "ask_confirm", "apply_write_tool", "condition_then_reask", True,
                "Si {condicion}, lo acepto. ¿Confirmas?"),
    PendingRule("confirm_acceptance", "QUESTION", "CONDITIONAL", False, "no", "apply_write_tool", "supervisor_transfer", False,
                "No puedo garantizar esa condición. Lo he trasladado a un supervisor."),
    PendingRule("confirm_acceptance", "QUESTION", "DEFER", False, "no", "apply_write_tool", "defer_end", False,
                "Ok. Cuando estés disponible, vuelve a tramitar la operación."),
    PendingRule("confirm_acceptance", "QUESTION", "OTHER", False, "ask_acceptance", "apply_write_tool", "reask_only", False,
                "¿Aceptas la operación?"),
    PendingRule("confirm_acceptance", "UPDATE", None, True, "ask_confirm", "apply_write_tool", "update_then_reask_accept", False,
                "Actualizado {cambios}. ¿Aceptas ahora?"),
    PendingRule("confirm_acceptance", "UPDATE", "MINOR", True, "ask_confirm", "apply_write_tool", "update_then_reask_accept", False,
                "Actualizado {cambios}. ¿Aceptas ahora?"),
    PendingRule("confirm_acceptance", "UPDATE", "CRITICAL", True, "ask_confirm", "apply_write_tool", "recalc_then_reask_accept", False,
                "He actualizado {cambios}. ¿Aceptas el nuevo resultado?"),
    PendingRule("confirm_acceptance", "UPDATE", "PARTIAL", True, "ask_confirm", "apply_write_tool", "partial_change_reask_accept", False,
                "Cambio aplicado: {cambios}. ¿Aceptas el resto?"),
    PendingRule("confirm_acceptance", "CHANGE_INTENT", None, False, "ask_cancel", "apply_write_tool", "reask_cancel", True,
                "Para proceder con la {nueva_intencion} ¿cancelamos la {operacion_anterior}?"),
    PendingRule("confirm_acceptance", "CANCEL", None, False, "ask_cancel", "apply_write_tool", "reask_cancel", False,
                "¿Confirmas que deseas cancelar?"),
]


def _extract_json_obj(text: str) -> Dict[str, Any]:
    try:
        return json.loads(text)
    except Exception:
        pass
    try:
        m = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if m:
            return json.loads(m.group(0))
    except Exception:
        pass
    return {}


def _safe_upper(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    return str(value).strip().upper()


def _question_subtype(stage: str, question_type: str) -> str:
    qt = (question_type or "other").strip().lower()
    if stage in {"confirm_asked", "cancel_asked"} and qt in {"clarify", "summary"}:
        return "CLARIFY_OR_SUMMARY"
    if qt in {"clarify", "summary", "conditional", "defer", "other"}:
        return qt.upper()
    return "OTHER"


def _update_subtype(update_type: str) -> str:
    ut = (update_type or "minor").strip().lower()
    if ut not in {"minor", "critical", "partial"}:
        ut = "minor"
    return ut.upper()


def classify_pending_response(
    *,
    stage: str,
    llm_ctx: Dict[str, Any],
    history_since_cut: List[Dict[str, Any]],
    pending_args: Dict[str, Any],
    ask_spec: Optional[str],
    last_user_message: str,
) -> Dict[str, Any]:
    payload = {
        "last_user_message": last_user_message,
        "main_flow": llm_ctx.get("main_flow"),
        "main_flow_candidate": llm_ctx.get("main_flow_candidate"),
        "pending_info": llm_ctx.get("pending_info"),
        "pending_args": pending_args or {},
        "ask_spec": ask_spec or "",
        "views": llm_ctx.get("views") or {},
        "language": llm_ctx.get("uil") or "es",
        "history_since_cut": history_since_cut,
        "stage": stage,
        "last_user_turn": llm_ctx.get("last_user_turn") or "",
    }

    prompt = (
        "Eres un clasificador de respuestas en un flujo de confirmación/cancelación/aceptación.\n"
        "Devuelve SOLO un JSON válido con EXACTAMENTE estas claves:\n"
        "cancel_intent (true/false), change_intent (true/false), answer (\"yes\"|\"no\"|\"other\"), "
        "base_intent (\"YES\"|\"NO\"|\"QUESTION\"|\"UPDATE\"|\"CHANGE_INTENT\"|\"CANCEL\"), "
        "question_type (\"clarify\"|\"summary\"|\"conditional\"|\"defer\"|\"other\"), "
        "update_type (\"minor\"|\"critical\"|\"partial\"|\"none\"), condition_text (string), "
        "updated_args (object), overwrite_keys (list), has_updates (true/false).\n"
        "\n"
        "DEFINICIONES CLARAS (no inventes otras):\n"
        "- cancel_intent: true SOLO si el usuario quiere cancelar/parar/abandonar explícitamente la operación actual.\n"
        "- change_intent: true SOLO si el usuario quiere CAMBIAR a otra operación/objetivo distinto al actual\n"
        "  (ej: 'mejor quiero solo el precio, no contratar', 'cambia la intención'). Puede coexistir con cancel_intent si lo expresa.\n"
        "- answer: \"yes\" o \"no\" SOLO si el mensaje responde de forma directa a la pregunta de confirmación/aceptación\n"
        "  (sin añadir cambios ni preguntas). En cualquier otro caso usa \"other\".\n"
        "- base_intent: intención principal del mensaje. Usa esta prioridad si hay mezcla:\n"
        "  1) CANCEL (si cancel_intent=true)\n"
        "  2) CHANGE_INTENT (si change_intent=true)\n"
        "  3) UPDATE (si hay cambios de datos)\n"
        "  4) QUESTION (si el usuario hace una pregunta)\n"
        "  5) YES / NO (si responde explícitamente sí/no)\n"
        "  6) QUESTION (si no puedes decidir)\n"
        "- question_type:\n"
        "  * clarify: pide explicación o aclaración de lo que dijiste/procedimiento.\n"
        "  * summary: pide resumen/recapitulación.\n"
        "  * conditional: acepta/rechaza con condición (\"si...\", \"solo si...\", \"a menos que...\").\n"
        "  * defer: quiere posponer o dejar para luego (\"más tarde\", \"ahora no\").\n"
        "  * other: cualquier otra pregunta.\n"
        "- update_type:\n"
        "  * minor: corrección menor sin impacto en precio/resultado (typos, nombre, nota, pequeño ajuste no operativo).\n"
        "  * critical: cambia datos que afectan precio/resultado/viabilidad (servicio, fecha/hora, dirección, cantidad,\n"
        "    opciones, parámetros de pricing o campos clave de la orden).\n"
        "  * partial: el usuario actualiza SOLO algunos campos solicitados y deja otros pendientes sin responder.\n"
        "  * none: solo si has_updates=false.\n"
        "- condition_text: SOLO si question_type=conditional; en otro caso string vacío.\n"
        "- Si el usuario expresa una fecha relativa (hoy, mañana, próximo lunes, etc.), "
        "convierte a fecha ISO (YYYY-MM-DD) usando 'last_user_turn' como referencia temporal.\n"
        "\n"
        "REGLAS OPERATIVAS:\n"
        "- Usa SOLO last_user_message para decidir cancel_intent, change_intent, answer, base_intent, question_type y condition_text.\n"
        "- updated_args: completa campos faltantes en pending_args usando history_since_cut y views (NO inventes).\n"
        "- overwrite_keys: lista de campos en pending_args o ask_spec que el usuario pidió cambiar explícitamente.\n"
        "- No añadas claves nuevas que no existan en pending_args o en ask_spec.\n"
        "- has_updates: true si updated_args añade o cambia cualquier valor respecto a pending_args; false en caso contrario.\n"
        "- update_type: \"none\" si has_updates=false.\n"
        "- No uses markdown ni texto extra fuera del JSON.\n"
        f"Contexto JSON:\n{json.dumps(payload, ensure_ascii=False)}"
    )

    try:
        callbacks = (prompt_context or {}).get("callbacks")
        trace_metadata = dict((prompt_context or {}).get("trace_metadata") or {})
        invoke_config = build_langchain_config(
            callbacks=callbacks,
            metadata={
                **trace_metadata,
                "node": "gestion_pending_classify",
            },
            auto_langfuse=not callbacks,
        )
        mini_resp = llm_dec.invoke(prompt, config=invoke_config)
        content = getattr(mini_resp, "content", "") or ""
        data = _extract_json_obj(content)
    except Exception:
        logger.exception("[gestion_pending] error clasificando pending_info")
        data = {}

    cancel_intent = bool(data.get("cancel_intent"))
    change_intent = bool(data.get("change_intent"))
    answer = (data.get("answer") or "other").strip().lower()
    base_intent_raw = _safe_upper(data.get("base_intent"))
    question_type = (data.get("question_type") or "other")
    update_type = (data.get("update_type") or "none")
    condition_text = (data.get("condition_text") or "").strip()
    updated_args = data.get("updated_args") or {}
    overwrite_keys = [k for k in (data.get("overwrite_keys") or []) if isinstance(k, str)]
    has_updates = bool(data.get("has_updates"))

    allowed_intents = {"YES", "NO", "QUESTION", "UPDATE", "CHANGE_INTENT", "CANCEL"}
    base_intent = base_intent_raw if base_intent_raw in allowed_intents else ""
    if not base_intent:
        base_intent = "QUESTION"
        if cancel_intent:
            base_intent = "CANCEL"
        elif change_intent:
            base_intent = "CHANGE_INTENT"
        elif has_updates:
            base_intent = "UPDATE"
        elif answer == "yes":
            base_intent = "YES"
        elif answer == "no":
            base_intent = "NO"

    subtype = None
    if base_intent == "QUESTION":
        subtype = _question_subtype(stage, question_type)
    elif base_intent == "UPDATE":
        subtype = _update_subtype(update_type)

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
    }


def get_pending_rule(
    *,
    stage: str,
    base_intent: str,
    subtype: Optional[str],
    requires_arg_change: bool,
) -> Optional[PendingRule]:
    for rule in PENDING_RULES:
        if rule.stage != stage:
            continue
        if rule.base_intent != base_intent:
            continue
        if rule.subtype is not None and rule.subtype != subtype:
            continue
        if rule.requires_arg_change is not None and rule.requires_arg_change != requires_arg_change:
            continue
        return rule
    return None


def _extract_placeholders(template: str) -> Set[str]:
    return set(re.findall(r"\{(\w+)\}", template or ""))


def _describe_changes(old_args: Dict[str, Any], new_args: Dict[str, Any]) -> str:
    if not isinstance(old_args, dict):
        old_args = {}
    if not isinstance(new_args, dict):
        new_args = {}
    changes: List[str] = []
    for key in sorted(set(old_args.keys()) | set(new_args.keys())):
        old_val = old_args.get(key)
        new_val = new_args.get(key)
        if old_val != new_val:
            changes.append(f"{key}={new_val}")
    return ", ".join(changes)


def _extract_first_missing_field(ask_spec: Optional[str]) -> str:
    if not ask_spec:
        return ""
    line = str(ask_spec).splitlines()[0].strip()
    if not line:
        return ""
    if "campo=" in line:
        return line.split("campo=", 1)[1].split("|")[0].strip()
    if ":" in line:
        return line.split(":", 1)[0].strip()
    return line


def _format_flow_label(flow: Optional[str]) -> str:
    if not flow:
        return ""
    return str(flow).replace(":", " ")


def _wrap_tactical(content: str) -> str:
    c = (content or "").strip()
    if not c:
        return ""
    return f"[BLOQUE: TACTICAL]\n{c}\n[/BLOQUE: TACTICAL]"


PROMPT_MINI = ChatPromptTemplate.from_messages([
    ("system", "{system_core}"),
    ("system", "{tools_catalog_block}"),
    ("system", "{knowledge_block}"),
    ("system", "{llm_ctx_block}"),
    ("system", "{style_block}"),
    ("system", "{tactical_block}"),
    MessagesPlaceholder("messages"),
    ("system", "{render_block}"),
    ("system", "{reinforce_block}"),
])


def _generate_response_payload(
    required_keys: Iterable[str],
    payload: Dict[str, Any],
    prompt_context: Optional[Dict[str, Any]],
) -> Dict[str, str]:
    keys = sorted(set(required_keys))
    if not keys:
        return {}

    prompt = (
        "Devuelve SOLO un JSON con estas claves: "
        + ", ".join(keys)
        + ".\n"
        "Reglas:\n"
        "- Usa el contexto JSON proporcionado y, si está presente, el bloque KNOWLEDGE del prompt.\n"
        "- 'respuesta': responde a la pregunta del usuario de forma breve.\n"
        "- 'resumen': resume la operación pendiente de forma breve.\n"
        "- 'condicion': extrae la condición explícita del usuario.\n"
        "- 'nueva_intencion' y 'operacion_anterior': descríbelas en pocas palabras.\n"
        "- No uses markdown ni texto extra fuera del JSON.\n"
        f"Contexto JSON:\n{json.dumps(payload, ensure_ascii=False)}"
    )

    try:
        callbacks = (prompt_context or {}).get("callbacks")
        trace_metadata = dict((prompt_context or {}).get("trace_metadata") or {})
        invoke_config = build_langchain_config(
            callbacks=callbacks,
            metadata={
                **trace_metadata,
                "node": "gestion_pending_response",
            },
            auto_langfuse=not callbacks,
        )
        if prompt_context and prompt_context.get("db"):
            vars_prompt = build_prompt_vars(
                db=prompt_context["db"],
                patron=PatronEnum.BASIC_DUAL_AGENT,
                agente=AgenteEnum.ORQUESTADOR_INTERLOCUTOR,
                empresa_id=prompt_context.get("empresa_id"),
                locale="",
                chat_mode=prompt_context.get("chat_mode"),
                tools_catalog_text=prompt_context.get("tools_catalog_text") or "",
                business_catalog_text=prompt_context.get("business_catalog_text") or "",
                llm_ctx_text=prompt_context.get("llm_ctx_text") or "",
                summary_text=prompt_context.get("summary_text") or "",
                cache_ttl_seconds=86400,
                procedimiento=prompt_context.get("procedimiento"),
                sys_injected=None,
                trace_id=prompt_context.get("trace_id"),
            )
            vars_prompt["tactical_block"] = _wrap_tactical(prompt)
            messages = [HumanMessage(content=str(payload.get("last_user_message") or ""))]
            formatted = PROMPT_MINI.format_messages(messages=messages, **vars_prompt)
            resp = llm_dec.invoke(formatted, config=invoke_config)
        else:
            resp = llm_dec.invoke(prompt, config=invoke_config)
        content = getattr(resp, "content", "") or ""
        data = _extract_json_obj(content)
    except Exception:
        logger.exception("[gestion_pending] error generando respuesta")
        data = {}

    return {k: str(data.get(k) or "") for k in keys}


def build_pending_message(
    *,
    rule: PendingRule,
    last_user_message: str,
    llm_ctx: Dict[str, Any],
    pending_args: Dict[str, Any],
    updated_args: Dict[str, Any],
    ask_spec: Optional[str],
    condition_text: str,
    history_since_cut: List[Dict[str, Any]],
    prompt_context: Optional[Dict[str, Any]] = None,
) -> Optional[str]:
    template = rule.message_template or ""
    if not template:
        return None

    placeholders = _extract_placeholders(template)
    values: Dict[str, str] = {}

    if "cambios" in placeholders:
        values["cambios"] = _describe_changes(pending_args, updated_args)
    if "campo_faltante" in placeholders:
        values["campo_faltante"] = _extract_first_missing_field(ask_spec)
    if "condicion" in placeholders and condition_text:
        values["condicion"] = condition_text
    if "nueva_intencion" in placeholders:
        values["nueva_intencion"] = _format_flow_label(llm_ctx.get("main_flow_candidate"))
    if "operacion_anterior" in placeholders:
        values["operacion_anterior"] = _format_flow_label(llm_ctx.get("main_flow"))

    missing = {k for k in placeholders if not values.get(k)}
    if rule.requires_response:
        payload = {
            "last_user_message": last_user_message,
            "llm_ctx": llm_ctx,
            "pending_args": pending_args,
            "updated_args": updated_args,
            "ask_spec": ask_spec or "",
            "history_since_cut": history_since_cut,
        }
        logger.info(
            "[pending_message] requires_response message_type=%s placeholders=%s",
            rule.message_type,
            sorted(placeholders),
            extra={"topic": "pending_rule"},
        )
        llm_values = _generate_response_payload(placeholders, payload, prompt_context)
        for key, val in llm_values.items():
            if val:
                values[key] = val
        missing = {k for k in placeholders if not values.get(k)}

    # Evita dejar placeholders sin sustituir
    for key in placeholders:
        values.setdefault(key, "")

    try:
        rendered = template.format(**values).strip()
    except Exception:
        rendered = template

    if not rendered:
        return rendered

    callbacks = (prompt_context or {}).get("callbacks")
    trace_metadata = dict((prompt_context or {}).get("trace_metadata") or {})
    return generate_message_variant(
        rendered,
        llm_ctx.get("uil") or "es",
        callbacks=callbacks,
        metadata={
            **trace_metadata,
            "node": "gestion_pending_variant",
        },
    )
