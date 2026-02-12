from __future__ import annotations

from dataclasses import dataclass
import random
from app.graph.utils.message_variants import generate_message_variant
from typing import Any, Dict, Optional, Literal, List
from uuid import uuid4


@dataclass(frozen=True)
class ProcedureDecision:
    action: Literal["tool_call", "message", "llm_message"]
    proc_label: str
    procedure: Optional[str]
    why: Optional[str]
    tool_call: Optional[Dict[str, Any]]
    message: Optional[str]
    message_to_user: Optional[str]

@dataclass(frozen=True)
class ProcedureRule:
    proc_label: str
    action: Literal["tool_call", "message", "llm_message"]
    procedure: Optional[str] = None
    message_key: Optional[str] = None
    message_key_new: Optional[str] = None
    message_key_same: Optional[str] = None
    require_flow_mismatch: bool = False


_PROC_MAIN_FLOW = "__MAIN_FLOW__"
_PROC_CANCEL_CURRENT = "__CANCEL_CURRENT_PROCEDURE__"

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
        proc_label="CANCELAR_PROCEDIMIENTO",
        action="tool_call",
        procedure=_PROC_CANCEL_CURRENT,
        message_key_new="cancelar_new",
        message_key_same="cancelar_same",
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
        action="llm_message",
        message_key="pregunta_general",
    ),
    ProcedureRule(
        proc_label="HELP_REQUEST",
        action="tool_call",
        procedure="crear:solicitud_ayuda",
        message_key_new="help_request_new",
        message_key_same="help_request_same",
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
        proc_label="CUOTAS_CONSULTAR",
        action="tool_call",
        procedure="consultar:cuotas",
        message_key_new="cuotas_new",
        message_key_same="cuotas_same",
    ),
    ProcedureRule(
        proc_label="PREGUNTA_GENERAL",
        action="llm_message",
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
        "greeting": [
            "Saludos",
            "Hola",
            "Buenas",
            "Hola de nuevo",
            "Encantado de ayudarte",
        ],
        "apertura_social": [
            "¿En qué puedo ayudar?",
            "¿Cómo puedo ayudarte hoy?",
            "¿En qué te puedo ayudar?",
            "Dime, ¿qué necesitas?",
            "¿Qué puedo hacer por ti?",
        ],
        "no_intent_flow_mismatch": [
            "Puedo ayudarte con contratación, cambios, cancelaciones o cotizaciones. ¿En qué puedo ayudar?",
            "Puedo ayudarte con contratar, modificar, cancelar o cotizar servicios. ¿Qué necesitas?",
            "Estoy aquí para ayudarte con contratación, cambios, cancelaciones o cotizaciones. ¿Cómo seguimos?",
            "Puedo ayudarte con contratación, cambios, cancelaciones o cotizaciones. ¿Qué te gustaría hacer?",
            "Puedo asistirte en contratación, modificaciones, cancelaciones o cotizaciones. ¿En qué te ayudo?",
        ],
        "contratar_new": [
            "Puedo ayudarte con la contratación.",
            "Puedo ayudarte a contratar el servicio.",
            "Te ayudo con la contratación.",
            "Perfecto, vamos con la contratación.",
            "Vamos a gestionar la contratación.",
        ],
        "contratar_same": [
            "Continuemos con la contratación.",
            "Sigamos con la contratación.",
            "Retomemos la contratación.",
            "Vamos a continuar con la contratación.",
            "Seguimos con la contratación.",
        ],
        "modificar_new": [
            "Puedo ayudarte con los cambios.",
            "Puedo ayudarte a modificar el servicio.",
            "Te ayudo con la modificación.",
            "Vamos con los cambios.",
            "Perfecto, hacemos las modificaciones.",
        ],
        "modificar_same": [
            "Continuemos con el proceso.",
            "Sigamos con el proceso.",
            "Retomemos el proceso.",
            "Vamos a continuar con el proceso.",
            "Seguimos con el proceso.",
        ],
        "cancelar_new": [
            "Puedo ayudarte con la cancelación.",
            "Te ayudo con la cancelación.",
            "Vamos a gestionar la cancelación.",
            "Perfecto, realizamos la cancelación.",
            "Iniciemos la cancelación.",
        ],
        "cancelar_same": [
            "Continuemos con el proceso.",
            "Sigamos con el proceso.",
            "Retomemos el proceso.",
            "Vamos a continuar con el proceso.",
            "Seguimos con el proceso.",
        ],
        "cotizacion_new": [
            "Puedo ayudarte con la cotización.",
            "Te ayudo con la cotización.",
            "Vamos a preparar la cotización.",
            "Perfecto, hacemos la cotización.",
            "Iniciemos la cotización.",
        ],
        "cotizacion_same": [
            "Continuemos con el proceso.",
            "Sigamos con el proceso.",
            "Retomemos el proceso.",
            "Vamos a continuar con el proceso.",
            "Seguimos con el proceso.",
        ],
        "interes_new": [
            "Puedo ayudarte con una cotización para ese servicio.",
            "Te ayudo con una cotización de ese servicio.",
            "Perfecto, preparo una cotización para ese servicio.",
            "Vamos a cotizar ese servicio.",
            "Te ayudo a cotizar ese servicio.",
        ],
        "interes_same": [
            "Perfecto, continuemos con la cotización.",
            "Genial, seguimos con la cotización.",
            "Bien, retomemos la cotización.",
            "Continuemos con la cotización.",
            "Seguimos con la cotización.",
        ],
        "help_request_new": [
            "Te pondré en contacto con una persona para ayudarte.",
            "Voy a escalar tu solicitud a una persona del equipo.",
            "Te contacto con un agente humano para que te ayude.",
            "Derivo tu consulta a una persona para darte una mejor ayuda.",
            "Ahora mismo te derivo con soporte humano.",
        ],
        "help_request_same": [
            "Seguimos con el contacto con una persona.",
            "Continuamos con la solicitud de ayuda humana.",
            "Retomamos la solicitud de ayuda humana.",
            "Seguimos con la derivación a un agente humano.",
            "Continuamos con la ayuda humana.",
        ],
        "accesos_new": [
            "Puedo ayudarte con el proceso.",
            "Te ayudo con el proceso.",
            "Vamos con el proceso.",
            "Perfecto, iniciamos el proceso.",
            "Empecemos con el proceso.",
        ],
        "accesos_same": [
            "Continuemos con el proceso.",
            "Sigamos con el proceso.",
            "Retomemos el proceso.",
            "Vamos a continuar con el proceso.",
            "Seguimos con el proceso.",
        ],
        "cuotas_new": [
            "Consulto tus cuotas.",
            "Voy a mostrarte tus cuotas.",
            "Te enseño las cuotas disponibles.",
        ],
        "cuotas_same": [
            "Continuemos con la consulta de cuotas.",
            "Sigamos con la consulta de cuotas.",
            "Retomemos la consulta de cuotas.",
            "Seguimos viendo las cuotas.",
        ],
        "pregunta_general": [
            "Puedo ayudarte con información sobre nuestros servicios.",
            "Te puedo dar información sobre nuestros servicios.",
            "Puedo explicarte nuestros servicios.",
            "Te ayudo con información de nuestros servicios.",
            "Puedo darte detalles de nuestros servicios.",
        ],
        "ambiguo": [
            "No he entendido bien lo que necesitas. ¿Puedes explicarlo con más detalle?",
            "No me queda claro lo que necesitas. ¿Puedes darme más detalles?",
            "No entendí del todo. ¿Podrías explicarlo mejor?",
            "No lo tengo claro. ¿Me das un poco más de contexto?",
            "¿Puedes aclarar lo que necesitas? No lo entendí bien.",
        ],
        "otro_new": [
            "Puedo ayudarte con el proceso.",
            "Te ayudo con el proceso.",
            "Vamos con el proceso.",
            "Perfecto, iniciamos el proceso.",
            "Empecemos con el proceso.",
        ],
        "otro_same": [
            "Continuemos con el proceso.",
            "Sigamos con el proceso.",
            "Retomemos el proceso.",
            "Vamos a continuar con el proceso.",
            "Seguimos con el proceso.",
        ],
    },
}


def _lang_key(lang_tag: str) -> str:
    return "es"

def _pick_template(templates: Dict[str, Any], key: str, fallback_key: str = "otro_new") -> str:
    options = templates.get(key) or templates.get(fallback_key) or []
    if isinstance(options, str):
        options = [options]
    return random.choice(options) if options else ""


def _build_saludo(llm_ctx: Dict[str, Any], lang_key: str) -> str:
    saludo_flag = llm_ctx.get("saludo")
    if saludo_flag is not None and int(saludo_flag) == 0:
        return ""
    templates = _LANG_TEMPLATES.get(lang_key, _LANG_TEMPLATES["es"])
    greeting = _pick_template(templates, "greeting", fallback_key="greeting")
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
    why = f"INTENT=actualizar| OBJECT=procedimiento | REASON= definir procedimiento"

    def _resolve_proc_to_cancel() -> str:
        current = (main_flow or "").strip()
        if not current or current in {"determinar:procedimiento", "definir:procedimiento"}:
            candidate = (main_flow_candidate or "").strip()
            if candidate and candidate not in {"determinar:procedimiento", "definir:procedimiento"}:
                current = candidate
        if not current:
            current = "actualizar:base"
        return current

    def _tool_with_msg(new_proc: str, msg_new: str, msg_same: str, label: str) -> ProcedureDecision:
        resp = msg_same if main_flow == new_proc else msg_new
        msg = _with_saludo(saludo, resp)
        msg = generate_message_variant(msg, lang_tag)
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

    def _cancel_current_with_msg(msg_new: str, msg_same: str, label: str) -> ProcedureDecision:
        proc_to_cancel = _resolve_proc_to_cancel()
        resp = msg_same if main_flow == proc_to_cancel else msg_new
        msg = _with_saludo(saludo, resp)
        msg = generate_message_variant(msg, lang_tag)
        args = {
            "procedimiento": proc_to_cancel,
            "message_to_user": msg,
        }
        call = _build_apply_write_call(
            tool="cancelar_procedimiento_tool",
            args=args,
            why=why,
            decision="yes",
        )
        return ProcedureDecision(
            action="tool_call",
            proc_label=label,
            procedure=proc_to_cancel,
            why=why,
            tool_call=call,
            message=None,
            message_to_user=msg,
        )

    rule = _get_rule(proc_label, main_flow, main_flow_candidate)
    label = rule.proc_label

    if rule.action == "llm_message":
        proc_value = "crear:respuesta"
        return ProcedureDecision(
            action="llm_message",
            proc_label=label,
            procedure=proc_value,
            why=why,
            tool_call=None,
            message=None,
            message_to_user=None,
        )

    if rule.action == "message":
        key = rule.message_key or "otro_new"
        msg = _with_saludo(saludo, _pick_template(templates, key, fallback_key="otro_new"))
        msg = generate_message_variant(msg, lang_tag)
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
    if proc_value == _PROC_CANCEL_CURRENT:
        if rule.message_key:
            msg_key_new = rule.message_key
            msg_key_same = rule.message_key
        else:
            msg_key_new = rule.message_key_new or "cancelar_new"
            msg_key_same = rule.message_key_same or msg_key_new
        msg_new = _pick_template(templates, msg_key_new, fallback_key="cancelar_new")
        msg_same = _pick_template(templates, msg_key_same, fallback_key="cancelar_same")
        return _cancel_current_with_msg(msg_new, msg_same, label)
    if not proc_value:
        proc_value = "actualizar:base"

    if rule.message_key:
        msg_key_new = rule.message_key
        msg_key_same = rule.message_key
    else:
        msg_key_new = rule.message_key_new or "otro_new"
        msg_key_same = rule.message_key_same or msg_key_new
    msg_new = _pick_template(templates, msg_key_new, fallback_key="otro_new")
    msg_same = _pick_template(templates, msg_key_same, fallback_key="otro_same")
    return _tool_with_msg(proc_value, msg_new, msg_same, label)
