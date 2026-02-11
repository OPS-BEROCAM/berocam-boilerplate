from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional, Literal, List
from uuid import uuid4


@dataclass(frozen=True)
class ProcedureDecision:
    action: Literal["tool_call", "message"]
    proc_label: str
    procedure: Optional[str]
    why: Optional[str]
    tool_call: Optional[Dict[str, Any]]
    message: Optional[str]
    message_to_user: Optional[str]

@dataclass(frozen=True)
class ProcedureRule:
    proc_label: str
    action: Literal["tool_call", "message"]
    procedure: Optional[str] = None
    message_key: Optional[str] = None
    message_key_new: Optional[str] = None
    message_key_same: Optional[str] = None
    require_flow_mismatch: bool = False


_PROC_MAIN_FLOW = "__MAIN_FLOW__"

PROCEDURE_RULES: List[ProcedureRule] = [
    ProcedureRule(
        proc_label="APERTURA_SOCIAL",
        action="message",
        message_key="apertura_social",
    ),
    ProcedureRule(
        proc_label="NO_INTENT_FLOW_MISMATCH",
        action="tool_call",
        procedure=_PROC_MAIN_FLOW,
        message_key="no_intent_flow_mismatch",
        require_flow_mismatch=True,
    ),
    ProcedureRule(
        proc_label="CONTRATAR",
        action="tool_call",
        procedure="crear:orden",
        message_key_new="contratar_new",
        message_key_same="contratar_same",
    ),
    ProcedureRule(
        proc_label="MODIFICAR_CONTRATADO",
        action="tool_call",
        procedure="actualizar:orden",
        message_key_new="modificar_new",
        message_key_same="modificar_same",
    ),
    ProcedureRule(
        proc_label="CANCELAR",
        action="tool_call",
        procedure="eliminar:orden",
        message_key_new="cancelar_new",
        message_key_same="cancelar_same",
    ),
    ProcedureRule(
        proc_label="COTIZACION",
        action="tool_call",
        procedure="crear:cotizacion",
        message_key_new="cotizacion_new",
        message_key_same="cotizacion_same",
    ),
    ProcedureRule(
        proc_label="INTERES_SERVICIO",
        action="tool_call",
        procedure="crear:cotizacion",
        message_key_new="interes_new",
        message_key_same="interes_same",
    ),
    ProcedureRule(
        proc_label="ACCESOS_INVITADOS",
        action="tool_call",
        procedure="crear:acceso",
        message_key_new="accesos_new",
        message_key_same="accesos_same",
    ),
    ProcedureRule(
        proc_label="ACCESOS_INVITADOS_MODIFICAR",
        action="tool_call",
        procedure="actualizar:acceso",
        message_key_new="accesos_change_new",
        message_key_same="accesos_change_same",
    ),
    ProcedureRule(
        proc_label="ACCESOS_INVITADOS_CANCELAR",
        action="tool_call",
        procedure="eliminar:acceso",
        message_key_new="accesos_cancel_new",
        message_key_same="accesos_cancel_same",
    ),
    ProcedureRule(
        proc_label="PREGUNTA_GENERAL",
        action="message",
        message_key="pregunta_general",
    ),
    ProcedureRule(
        proc_label="AMBIGUO",
        action="message",
        message_key="ambiguo",
    ),
    ProcedureRule(
        proc_label="OTRO",
        action="tool_call",
        procedure="actualizar:base",
        message_key_new="otro_new",
        message_key_same="otro_same",
    ),
]

_LANG_TEMPLATES = {
    "es": {
        "greeting": "Saludos",
        "apertura_social": "¿En qué puedo ayudar?",
        "no_intent_flow_mismatch": "Puedo ayudarte con contratación, cambios, cancelaciones o cotizaciones. ¿En qué puedo ayudar?",
        "contratar_new": "Puedo ayudarte con la contratación.",
        "contratar_same": "Continuemos con la contratación.",
        "modificar_new": "Puedo ayudarte con los cambios.",
        "modificar_same": "Continuemos con el proceso.",
        "cancelar_new": "Puedo ayudarte con la cancelación.",
        "cancelar_same": "Continuemos con el proceso.",
        "cotizacion_new": "Puedo ayudarte con la cotización.",
        "cotizacion_same": "Continuemos con el proceso.",
        "interes_new": "Puedo ayudarte con una cotización para ese servicio.",
        "interes_same": "Perfecto, continuemos con la cotización.",
        "accesos_new": "Puedo ayudarte con el proceso.",
        "accesos_same": "Continuemos con el proceso.",
        "accesos_change_new": "Puedo ayudarte a modificar el acceso.",
        "accesos_change_same": "Continuemos con la modificación.",
        "pregunta_general": "Puedo ayudarte con información sobre nuestros servicios.",
        "ambiguo": "No he entendido bien lo que necesitas. ¿Puedes explicarlo con más detalle?",
        "otro_new": "Puedo ayudarte con el proceso.",
        "otro_same": "Continuemos con el proceso.",
    },
}


def _lang_key(lang_tag: str) -> str:
    return "es"


def _build_saludo(llm_ctx: Dict[str, Any], lang_key: str) -> str:
    saludo_flag = llm_ctx.get("saludo")
    if saludo_flag is not None and int(saludo_flag) == 0:
        return ""
    greeting = _LANG_TEMPLATES.get(lang_key, _LANG_TEMPLATES["es"])["greeting"]
    nombre = ((llm_ctx.get("views") or {}).get("user") or {}).get("nombre")
    if nombre:
        return f"{greeting} {nombre}".strip()
    return greeting


def _with_saludo(saludo: str, text: str) -> str:
    if not saludo:
        return text
    return f"{saludo} {text}".strip()


def _build_apply_write_call(
    *,
    tool: str,
    args: Dict[str, Any],
    why: str,
    decision: str = "yes",
) -> Dict[str, Any]:
    return {
        "id": f"tc_{uuid4().hex}",
        "name": "apply_write_tool",
        "args": {
            "decision": decision,
            "tool": tool,
            "args": args or {},
            "why": why,
        },
    }

def _get_rule(proc_label: str, main_flow: str, main_flow_candidate: str) -> ProcedureRule:
    label = (proc_label or "").strip().upper()
    for rule in PROCEDURE_RULES:
        if rule.proc_label != label:
            continue
        if rule.require_flow_mismatch and (not main_flow or main_flow == main_flow_candidate):
            continue
        return rule
    # Fallback determinista
    for rule in PROCEDURE_RULES:
        if rule.proc_label == "OTRO":
            return rule
    return PROCEDURE_RULES[-1]

def define_next_procedure(
    *,
    proc_label: str,
    llm_ctx: Dict[str, Any],
    lang_tag: str,
    intent_evidence: str = "",
) -> ProcedureDecision:
    lang_key = _lang_key(lang_tag)
    templates = _LANG_TEMPLATES.get(lang_key, _LANG_TEMPLATES["es"])
    saludo = _build_saludo(llm_ctx, lang_key)
    main_flow = (llm_ctx.get("main_flow") or "").strip()
    main_flow_candidate = (llm_ctx.get("main_flow_candidate") or "").strip()
    lang_for_why = (lang_tag or "es").strip()
    why = f"INTENT=actualizar| OBJECT=procedimiento | REASON=LANG={lang_for_why} definir procedimiento"

    def _tool_with_msg(new_proc: str, msg_new: str, msg_same: str, label: str) -> ProcedureDecision:
        resp = msg_same if main_flow == new_proc else msg_new
        msg = _with_saludo(saludo, resp)
        args = {
            "changes": [
                {"main_flow": new_proc},
                {"main_flow_candidate": new_proc},
            ],
            "message_to_user": msg,
        }
        call = _build_apply_write_call(tool="actualizar_refs_tool", args=args, why=why, decision="yes")
        return ProcedureDecision(
            action="tool_call",
            proc_label=label,
            procedure=new_proc,
            why=why,
            tool_call=call,
            message=None,
            message_to_user=msg,
        )

    rule = _get_rule(proc_label, main_flow, main_flow_candidate)
    label = rule.proc_label

    if rule.action == "message":
        key = rule.message_key or "otro_new"
        msg = _with_saludo(saludo, templates.get(key, templates["otro_new"]))
        return ProcedureDecision(
            action="message",
            proc_label=label,
            procedure=None,
            why=why,
            tool_call=None,
            message=msg,
            message_to_user=None,
        )

    proc_value = rule.procedure or ""
    if proc_value == _PROC_MAIN_FLOW:
        proc_value = main_flow
    if not proc_value:
        proc_value = "actualizar:base"

    if rule.message_key:
        msg_key_new = rule.message_key
        msg_key_same = rule.message_key
    else:
        msg_key_new = rule.message_key_new or "otro_new"
        msg_key_same = rule.message_key_same or msg_key_new
    msg_new = templates.get(msg_key_new, templates["otro_new"])
    msg_same = templates.get(msg_key_same, templates["otro_same"])
    return _tool_with_msg(proc_value, msg_new, msg_same, label)
