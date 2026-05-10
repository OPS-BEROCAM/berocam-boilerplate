#app/graph/utils/gran_hermano.py
# Helpers para validación y reparación de respuestas del LLM.
# Este módulo centraliza:
# - La detección de errores estructurales en la respuesta del modelo:
#     * Si hay texto → debe incluir bloque [why] ... [/].
#     * El texto no puede ser solo el WHY.
#     * Si hay tool_calls → cada tool debe incluir 'why' bien formateado.
#     * No se permiten respuestas vacías (sin texto, tools o WHY).
# - La construcción del prompt de “Gran Hermano” para que el LLM rehaga
#   la respuesta cuando se detecta un error.
# - El fallback final: si el LLM no consigue corregirse, se abre un
#   help_request humano y se genera un mensaje seguro al usuario, opcionalmente
#   usando un mini-modelo para adaptar idioma y tono.
# Este módulo no contiene lógica de negocio, solo garantías de forma/estructura.

from __future__ import annotations

from json import tool
import re
import json
from app.utils.logger import logger
from dataclasses import dataclass
from typing import Dict, Any, List, Literal, Optional

from langchain_core.messages import (
    AIMessage,
    HumanMessage,
    SystemMessage,
    BaseMessage,
)
from langchain_core.language_models import BaseLanguageModel

from app.crud.help_request import crud_help_request
from app.schemas.help_request import HelpRequestCreate, HelpRequestUpdate
from app.graph.state.state_types import LGState
from app.services.langfuse import build_langchain_config


# ================================================================
#                      UTILIDADES PARA WHY
# ================================================================

# Bloque con forma [why] ... [/]
WHY_RE = re.compile(r"\[why\](.*?)\[/\]", flags=re.DOTALL | re.IGNORECASE)


def extract_why_block(text: str | None) -> str:
    """
    Extrae el contenido interior del bloque [why] ... [/].
    Devuelve cadena vacía si no existe.
    """
    if not text:
        return ""
    m = WHY_RE.search(text)
    return m.group(1).strip() if m else ""


def parse_why(raw: str) -> Dict[str, str]:
    """
    Convierte un WHY en dict clave/valor.

    Admite tanto:
      - "INTENT=crear | OBJECT=orden | REASON=..."  (caso tools)
      - "[why] INTENT=... | ... [/]"               (si alguien lo mete con tags)

    No usamos DECISION para lógica, pero se parsea igual si existe.
    """
    if not raw:
        return {}

    # Si viene con [why] ... [/], lo pelamos
    inner = extract_why_block(raw) or raw
    parts = [p.strip() for p in inner.split("|")]

    result: Dict[str, str] = {}
    for p in parts:
        if "=" in p:
            k, v = p.split("=", 1)
            result[k.strip().upper()] = v.strip()
    return result


def is_valid_why_text(raw: str) -> bool:
    """
    Comprueba si un WHY está "bien formateado":
      - Debe contener al menos INTENT, OBJECT y REASON.
    (No exigimos DECISION porque no está estructurado en tu caso.)
    """
    parsed = parse_why(raw)
    required = {"INTENT", "OBJECT", "REASON"}
    if not required.issubset(parsed.keys()):
        return False
    return True


def split_body_and_why(ai: AIMessage) -> tuple[str, str]:
    """
    Separa el contenido del mensaje en:
      - body: texto sin el bloque [why] ... [/]
      - why_block: contenido interior del bloque [why] ... [/], si lo hay
    """
    content = ai.content or ""
    why_block = extract_why_block(content)
    body = WHY_RE.sub("", content).strip()
    return body, why_block


# ================================================================
#                         MODELO DE ISSUE
# ================================================================

IssueKind = Literal[
    "missing_why_for_text",        # Hay texto, pero no hay [why] en el texto
    "only_why_no_tools",           # Solo hay WHY en texto, sin cuerpo y sin tools
    "empty_no_text_no_tools",      # Mensaje completamente vacío
    "invalid_or_missing_tool_why", # Alguna tool sin parámetro why válido
    "why_not_first_line",          # WHY existe pero no es la primera linea del texto
    "literal_apply_write_in_text", # DECISION=call_tool pero tool escrita como texto
    "procedure_update_required",   # Acción propuesta sin procedimiento actualizado
    "ask_user_without_procedure_update",  # DECISION=ask_user sin actualizar procedimiento
    "decision_call_tool_without_tool",   # DECISION=call_tool sin tool_call real
]

# Decisiones que implican ejecución/gestión operativa y, por tanto,
# deben venir acompañadas de una tool_call real.
DECISIONS_REQUIRING_TOOLCALL = {
    "call_tool",
    "ask_confirm",
    "confirm",
    "ask_cancel",
    "ask_acceptance",
    "yes",
    "no",
    "continue",
    "revise",
}


@dataclass
class GranHermanoIssue:
    """
    Representa un problema estructural en la respuesta del LLM que
    requiere reparación (Gran Hermano) o fallback a humano.
    """
    kind: IssueKind
    ai_msg: AIMessage
    why_text: str           # WHY global (si normalize_ai_message te lo da)
    why_dict: Dict[str, str]
    reason: str             # Mensaje corto para logs
    extra: Dict[str, Any] | None = None


# ================================================================
#       CHEQUEO ESPECÍFICO DE WHY EN TOOL_CALLS (PARÁMETRO why)
# ================================================================

def check_tools_why(ai_msg: AIMessage) -> Optional[Dict[str, Any]]:
    """
    Valida que TODAS las tool_calls tengan un parámetro 'why' bien formateado.

    Formato esperado de cada tool_call (LangChain / OpenAI-style):
      {
        "id": "...",
        "type": "function",
        "function": {
            "name": "mi_tool",
            "arguments": "{ ...json... }"
        }
      }

    Reglas:
      - Debe existir arguments parseable como JSON.
      - Debe existir args["why"].
      - args["why"] debe cumplir is_valid_why_text().
    """
    tool_calls = (ai_msg.additional_kwargs or {}).get("tool_calls") or []
    if not tool_calls:
        return None  # sin tools → aquí no hay issue (se valida en otro lado)

    for tc in tool_calls:
        fn = (tc.get("function") or {})
        name = fn.get("name") or "<unknown_tool>"
        raw_args = fn.get("arguments")

        # arguments puede venir ya como dict o como string JSON
        if isinstance(raw_args, str):
            try:
                args = json.loads(raw_args)
            except Exception:
                return {
                    "tool_name": name,
                    "reason": f"arguments de tool '{name}' no es JSON válido",
                }
        elif isinstance(raw_args, dict):
            args = raw_args
        else:
            args = {}
            if raw_args is not None:
                # formato raro no esperado
                return {
                    "tool_name": name,
                    "reason": f"arguments de tool '{name}' tiene tipo inesperado",
                }

        raw_why = args.get("why")
        if not raw_why:
            return {
                "tool_name": name,
                "reason": f"tool '{name}' no tiene parámetro 'why'",
            }

        if not is_valid_why_text(str(raw_why)):
            return {
                "tool_name": name,
                "why": str(raw_why),    
                "reason": f"tool '{name}' tiene parámetro 'why' mal formateado",
            }

    # Si llegamos aquí, todas las tools tienen WHY correcto
    return None


# ================================================================
#        DETECCIÓN DE PROBLEMAS EN RESPUESTAS DEL LLM
# ================================================================

def detectar_problema_gran_hermano(
    ai_msg: AIMessage,
    why_text: str | None,
    parsed_why: Dict[str, str] | None = None,
    main_flow: str | None = None,
) -> Optional[GranHermanoIssue]:
    """
    Detecta si la respuesta del LLM incumple las reglas:

    1. Mensaje vacío: sin texto, sin tool_calls y sin WHY global.
    2. Texto sin WHY cuando no hay tool_calls.
    3. Texto compuesto solo por WHY, sin cuerpo ni tool_calls.
    4. Si hay TOOL_CALLS:
       - Cada tool debe tener un parámetro 'why' bien formateado
         (INTENT, OBJECT, REASON al menos).

    Parámetros:
      ai_msg    : mensaje original del LLM (AIMessage).
      why_text  : WHY global devuelto por normalize_ai_message (si lo usas).
      parsed_why: WHY global ya parseado si lo tienes; si no, se ignora aquí.

    Devuelve:
      - GranHermanoIssue si hay problema.
      - None si la respuesta es estructuralmente válida.
    """

    why_text = why_text or ""

    body, why_block = split_body_and_why(ai_msg)
    # parsed_why (global) no lo usamos para reglas, pero lo dejamos
    parsed_why = parsed_why or parse_why(why_text or why_block)

    tool_calls = (ai_msg.additional_kwargs or {}).get("tool_calls") or []

    has_body = bool(body.strip())
    has_tools = bool(tool_calls)
    has_why_in_text = bool(why_block.strip())
    has_why_any = bool(why_text.strip()) or has_why_in_text

    # Texto "plano" para verificar posicion del WHY
    content_raw = ai_msg.content or ""
    if isinstance(content_raw, list):
        parts: List[str] = []
        for seg in content_raw:
            if isinstance(seg, dict) and seg.get("type") == "text":
                t = seg.get("text", "")
                if isinstance(t, str) and t.strip():
                    parts.append(t)
        content_str = "\n".join(parts)
    else:
        content_str = str(content_raw)

    # Ignora espacios y saltos de línea iniciales antes de validar posición del WHY
    content_str = content_str.lstrip()
    content_str_norm = content_str.lower()

    # ---- Caso 1: mensaje completamente vacío ----
    if not has_body and not has_tools and not has_why_any:
        return GranHermanoIssue(
            kind="empty_no_text_no_tools",
            ai_msg=ai_msg,
            why_text=why_text,
            why_dict=parsed_why,
            reason="Mensaje vacío: sin texto, sin tools y sin WHY",
        )

    # ---- Caso 2: hay texto, pero el texto no incluye bloque [why] ----
    # Solo aplica cuando no hay tool_calls, para permitir respuestas mixtas con tools.
    if has_body and not has_why_in_text and not has_tools:
        return GranHermanoIssue(
            kind="missing_why_for_text",
            ai_msg=ai_msg,
            why_text=why_text,
            why_dict=parsed_why,
            reason="Hay texto, pero el texto no incluye bloque [why]",
        )

    # ---- Caso 2b: DECISION=ask_user sin actualizar procedimiento ----
    if main_flow == "determinar:procedimiento" and parsed_why:
        intent_val = (parsed_why.get("intent") or parsed_why.get("INTENT") or "").strip().lower()
        decision_val = (parsed_why.get("decision") or parsed_why.get("DECISION") or "").strip().lower()
        if decision_val == "ask_user" and intent_val not in {"determinar", "consultar"}:
            return GranHermanoIssue(
                kind="ask_user_without_procedure_update",
                ai_msg=ai_msg,
                why_text=why_text,
                why_dict=parsed_why,
                reason="DECISION=ask_user sin procedimiento actualizado",
            )

    # ---- Caso 3: solo hay WHY en texto, sin cuerpo y sin tools ----
    # (texto compuesto únicamente por [why] ... [/])
    if has_why_in_text and not has_body and not has_tools:
        return GranHermanoIssue(
            kind="only_why_no_tools",
            ai_msg=ai_msg,
            why_text=why_text,
            why_dict=parsed_why,
            reason="Solo hay WHY en el texto, sin cuerpo ni tool_calls",
        )

    # ---- Caso 3b: WHY existe pero no es primera linea ----
    if has_why_in_text and not content_str_norm.startswith("[why]"):
        return GranHermanoIssue(
            kind="why_not_first_line",
            ai_msg=ai_msg,
            why_text=why_text,
            why_dict=parsed_why,
            reason=(
                "WHY presente pero no es la primera linea del texto "
                "(posible espacio en blanco antes de [why])"
            ),
        )

    # ---- Caso 3c: tool escrita como texto (apply_write_tool literal) ----
    if not has_tools and has_body:
        if re.search(r"\bapply_write_tool\s*\(", body) or "[LLM_TOOL_CALL]" in body:
            try:
                preview = body.strip().replace("\n", " ")
                if len(preview) > 200:
                    preview = preview[:197] + "..."
                logger.warning("[GRAN HERMANO] apply_write_tool literal detectado: %s", preview)
            except Exception:
                pass
            decision = (parsed_why.get("DECISION") or "").strip().lower()
            reason = "apply_write_tool escrito como texto sin tool_call"
            if decision:
                reason = f"DECISION={decision} con apply_write_tool escrito como texto"
            return GranHermanoIssue(
                kind="literal_apply_write_in_text",
                ai_msg=ai_msg,
                why_text=why_text,
                why_dict=parsed_why,
                reason=reason,
            )

    # ---- Caso 3d: DECISION operativa pero no hay tool_calls ----
    if not has_tools and parsed_why:
        decision = (parsed_why.get("decision") or parsed_why.get("DECISION") or "").strip().lower()
        if decision in DECISIONS_REQUIRING_TOOLCALL:
            return GranHermanoIssue(
                kind="decision_call_tool_without_tool",
                ai_msg=ai_msg,
                why_text=why_text,
                why_dict=parsed_why,
                reason=f"DECISION={decision} sin tool_call",
                extra={"decision": decision},
            )

    # ---- Caso 4: hay tools → validar parámetro 'why' de cada tool ----
    if has_tools:
        tool_issue = check_tools_why(ai_msg)
        if tool_issue:
            return GranHermanoIssue(
                kind="invalid_or_missing_tool_why",
                ai_msg=ai_msg,
                why_text=why_text,
                why_dict=parsed_why,
                reason=tool_issue["reason"],
                extra={"tool_name": tool_issue["tool_name"]},
            )

    # Si superamos todas las reglas, la respuesta es válida
    return None


# ================================================================
#           PROMPT DE REPARACIÓN (“GRAN HERMANO”)
# ================================================================

def construir_prompt_gran_hermano(
    issue: GranHermanoIssue,
    *,
    prompt_msgs_base: List[BaseMessage],
    attempt: int,
) -> List[BaseMessage]:
    """
    Construye el prompt para volver a invocar al MISMO LLM táctico
    en modo reparación, añadiendo un System explícito con instrucciones.
    Parte del prompt ya formateado que se usó en la llamada previa.
    """

    # 1) Partimos del prompt ya formateado
    prompt_msgs: List[BaseMessage] = list(prompt_msgs_base)

    # 2) Añadimos la última respuesta defectuosa para que el modelo sepa qué corregir,
    #    pero sin tool_calls para no romper la restricción de OpenAI.
    def _ai_text_only(msg: AIMessage) -> AIMessage:
        content = msg.content or ""
        if isinstance(content, list):
            parts: List[str] = []
            for seg in content:
                if isinstance(seg, dict) and seg.get("type") == "text":
                    t = seg.get("text", "")
                    if isinstance(t, str) and t.strip():
                        parts.append(t)
            content = "\n".join(parts)
        return AIMessage(
            content=content,
            id=getattr(msg, "id", None),
            response_metadata=getattr(msg, "response_metadata", None),
            additional_kwargs={},  # sin tool_calls
        )

    prompt_msgs.append(_ai_text_only(issue.ai_msg))

    # Resumen textual de tool_calls originales (si los había), para dar contexto sin violar la secuencia.
    tool_calls = (issue.ai_msg.additional_kwargs or {}).get("tool_calls") or []
    tool_calls_summary: List[str] = []
    for tc in tool_calls:
        fn = (tc.get("function") or {})
        name = fn.get("name") or "<tool>"
        raw_args = fn.get("arguments")
        args_txt = ""
        if isinstance(raw_args, str):
            args_txt = raw_args
        elif isinstance(raw_args, dict):
            try:
                args_txt = json.dumps(raw_args, ensure_ascii=False)
            except Exception:
                args_txt = str(raw_args)
        else:
            args_txt = str(raw_args)
        tool_calls_summary.append(f"- {name}: args={args_txt}")

    # 3) SystemMessage según tipo de issue
    if issue.kind == "missing_why_for_text":
        contenido_system = (
            f"INTENTO #{attempt}: Tu última respuesta contenía texto para el usuario, "
            "pero NO incluía un bloque [why] ... [/].\n\n"
            "Vuelve a generar la respuesta correcta, pero esta vez asegurando "
            "que el texto contiene un bloque [why] ... [/].,y en el idioma correcto definido por <LANG_TAG>"
        )

    elif issue.kind == "only_why_no_tools":
        contenido_system = (
            f"INTENTO #{attempt}: Tu última respuesta contenía ÚNICAMENTE un bloque [why] "
            "sin cuerpo adicional para el usuario ni tool_calls.\n\n"
            "Debes rehacer completamente la respuesta cumpliendo:\n"
            "1) Incluye un bloque [why] bien formado.\n"
            "2) Además del WHY, genera texto claro para el usuario y/o tool_calls "
            "siguiendo las reglas el prompt vigente.\n"
            "3) No menciones que estás corrigiendo nada."
        )

    elif issue.kind == "empty_no_text_no_tools":
        contenido_system = (
            f"INTENTO #{attempt}: Tu última respuesta estaba vacía: sin texto, sin WHY y "
            "sin tool_calls.\n\n"
            "Genera ahora una respuesta completa y correcta, asegurando que:\n"
            " - Si hay texto, incluye bloque [why] ... [/].\n"
            " - Si hay tools, las tools tienen parámetro 'why' bien formateado."
        )

    elif issue.kind == "invalid_or_missing_tool_why":
        tool_name = (issue.extra or {}).get("tool_name") or "<tool>"
        contenido_system = (
            f"INTENTO #{attempt}: Tu última respuesta incluye una llamada a la tool '{tool_name}' "
            "con un parámetro 'why' ausente o mal formateado.\n\n"
            "Debes volver a generar la respuesta asegurando que:\n"
            " 1) Cada tool_call incluye un campo 'why'.\n"
            " 2) Ese 'why' está bien formateado, con INTENT, OBJECT y REASON.\n"
            " 3) Si además hay texto para el usuario, el texto incluye bloque [why] "
            "... [/]."
             "4) Recoge de manera correcta el idiomoa definido por <LANG_TAG>."
        )
    elif issue.kind == "why_not_first_line":
        contenido_system = (
            f"INTENTO #{attempt}: Tu última respuesta incluye un bloque [why], "
            "pero NO está en la primera linea del texto.\n\n"
            "Debes rehacer la respuesta asegurando que:\n"
            "1) El bloque [why] sea la primera linea, sin texto ni espacios antes.\n"
            "2) El resto del mensaje sigue despues del WHY.\n"
            "3) Si hay tools, cada tool_call tiene 'why' bien formateado."
        )
    elif issue.kind == "literal_apply_write_in_text":
        contenido_system = (
            f"INTENTO #{attempt}: Tu última respuesta tenía DECISION=call_tool pero "
            "escribiste apply_write_tool como texto en el cuerpo.\n\n"
            "Debes corregirlo así:\n"
            "1) Emite una tool_call REAL a apply_write_tool (no texto literal).\n"
            "2) No escribas 'apply_write_tool(...)' en el contenido visible.\n"
            "3) Incluye el campo 'why' dentro de la tool_call con INTENT, OBJECT y REASON.\n"
            "4) Si no hay texto para el usuario, no incluyas bloque [why] en el contenido."
        )

    elif issue.kind == "procedure_update_required":
        contenido_system = (
            f"INTENTO #{attempt}: Se ha propuesto una acción concreta sin determinar "
            "el procedimiento a aplicar.\n\n"
            "Debes usar estrictamente el [BLOQUE: TACTICAL] para actualizar el procedimiento.\n"
            "No ejecutes tools ni confirmes acciones hasta que el procedimiento esté actualizado.\n"
            "Sigue el idioma correcto definido por <LANG_TAG>."
        )
    elif issue.kind == "ask_user_without_procedure_update":
        contenido_system = (
            f"INTENTO #{attempt}: Estás preguntando datos al usuario (DECISION=ask_user) "
            "sin haber actualizado el procedimiento desde determinar:procedimiento.\n\n"
            "Debes seguir estrictamente el [BLOQUE: TACTICAL] para actualizar el procedimiento "
            "y NO pedir datos operativos.\n"
            "Cambia el procedimiento con la tool de actualización y solo usa mensajes genéricos.\n"
            "Sigue el idioma correcto definido por <LANG_TAG>."
        )
    elif issue.kind == "decision_call_tool_without_tool":
        decision_hint = (issue.extra or {}).get("decision") or "operativa"
        contenido_system = (
            f"INTENTO #{attempt}: Tu última respuesta indicó DECISION={decision_hint} pero "
            "no emitiste ninguna tool_call real.\n\n"
            "Debes corregirlo así:\n"
            "1) Emite una tool_call REAL a apply_write_tool, siguiendo estrictamente el [BLOQUE: TACTICAL]\n"
            "2) No escribas la tool como texto en el contenido.\n"
            "3) Incluye un 'why' válido en la tool_call.\n"
            "4) Si no hay texto para el usuario, no incluyas bloque [why] en el contenido."
            "5) No pidas datos al usuario" 
            "6) Sigue el idioma correcto definido por <LANG_TAG>."
        )

    else:
        contenido_system = (
            f"INTENTO #{attempt}: La respuesta es incoherente con las reglas del agente. "
            "Regenérala correctamente, asegurando que:\n"
            " - El texto incluye bloque [why] cuando existe texto.\n"
            " - Todas las tools tienen parámetro 'why' válido.\n"
            " - Nunca devuelves solo WHY sin texto ni tools."
            " - Recoge de manera correcta el idioma definido por <LANG_TAG>."
        )

  

    if tool_calls_summary:
        contenido_system += (
            "\n\nNota: se han eliminado las tool_calls del último mensaje para evitar errores de formato, "
            "pero debes corregirlas. Estas fueron las tool_calls previas (faltaba 'why' o estaba mal formateado):\n"
            + "\n".join(tool_calls_summary)
        )

    prompt_msgs.append(SystemMessage(content=contenido_system))

    return prompt_msgs


# ================================================================
#   MINI-MODELO PARA REDACTAR MENSAJE AL USUARIO (IDIOMA/TONO)
# ================================================================

def redactar_mensaje_usuario_con_minimodelo(
    state: LGState,
    mini_model: BaseLanguageModel,
    lang_hint: Optional[str] = None,
) -> str:
    """
    Usa los últimos 3 mensajes del usuario para que el mini-modelo:
      - deduzca idioma y tono,
      - redacte un mensaje breve explicando el escalado a soporte humano.
    """

    messages: List[BaseMessage] = state.get("messages") or []

    last_users: List[HumanMessage] = [
        m for m in reversed(messages) if isinstance(m, HumanMessage)
    ][:3]
    last_users = list(reversed(last_users))

    if not last_users:
        last_users = [HumanMessage(content="Hola, tengo un problema.")]

    user_snippets: List[str] = []
    for i, m in enumerate(last_users, start=1):
        text = m.content if isinstance(m.content, str) else str(m.content)
        user_snippets.append(f"{i}) {text}")
    user_context = "\n".join(user_snippets)

    lang_line = f"Escribe el mensaje en el idioma '{lang_hint}'.\n" if lang_hint else ""
    sys = SystemMessage(
        content=(
            lang_line +
            "Redacta un mensaje breve (máximo 3 frases) al usuario utilizando "
            "el MISMO idioma y tono que se observa en los mensajes siguientes.\n\n"
            "El mensaje debe comunicar:\n"
            " - Ha ocurrido un problema interno al procesar su petición.\n"
            " - La consulta se ha escalado a una persona de soporte humano.\n"
            " - No se ejecutará ninguna acción automática hasta esa revisión.\n\n"
            "No menciones IA, modelos de lenguaje ni detalles técnicos."
        )
    )

    human = HumanMessage(
        content=(
            "Estos son los últimos mensajes del usuario:\n\n"
            f"{user_context}\n\n"
            "Redacta ahora el mensaje que se le mostrará."
        )
    )

    runnable_ctx = state.get("runnable") or {}
    invoke_config = build_langchain_config(
        callbacks=runnable_ctx.get("callbacks"),
        metadata={
            **dict(runnable_ctx.get("trace_metadata") or {}),
            "node": "gran_hermano",
            "step": "user_fallback",
        },
    )
    resp = mini_model.invoke([sys, human], config=invoke_config)
    text = resp.content if isinstance(resp.content, str) else str(resp.content)
    return text.strip()


def _extract_lang_from_reason(reason_text: str | None) -> Optional[str]:
    if not reason_text:
        return None
    m = re.search(r"LANG=([A-Za-z-]+)", reason_text)
    if not m:
        return None
    lang = m.group(1).strip().lower()
    if "-" in lang:
        lang = lang.split("-", 1)[0]
    return lang or None


def _resolve_error_lang(issue: GranHermanoIssue, state: LGState) -> str:
    reason = ""
    if isinstance(issue.why_dict, dict):
        reason = issue.why_dict.get("reason") or issue.why_dict.get("REASON") or ""
    if not reason and issue.why_text:
        parsed = parse_why(issue.why_text)
        reason = parsed.get("REASON") or issue.why_text
    lang = _extract_lang_from_reason(reason)
    if not lang:
        lang = (
            (state.get("lang") or (state.get("refs") or {}).get("lang") or "")
            .strip()
            .lower()
            or None
        )
    return lang or "es"


# ================================================================
#          FALLBACK FINAL → CREAR HELP_REQUEST HUMANO
# ================================================================

def crear_help_request_por_error(
    state: LGState,
    issue: GranHermanoIssue,
    clean_msg: Optional[AIMessage] = None,
    mini_model: Optional[BaseLanguageModel] = None,
) -> Dict[str, Any]:
    """
    Camino de salida cuando:
      - El LLM se ha equivocado, y
      - El modo reparación no deja el mensaje en estado válido.

    Acciones:
      1) Crear help_request en BBDD para soporte humano.
      2) Generar un mensaje seguro al usuario (sin tools) con WHY canónico.
    """

    runnable = state.get("runnable") or {}
    db = runnable.get("db")
    empresa_id = runnable.get("empresa_id") or state.get("empresa_id")
    user_id = runnable.get("user_id")
    session_id = runnable.get("session_id") or state.get("session_id")
    canal_id = None
    try:
        ctx_contact = (state.get("context") or {}).get("contact_info") or {}
        canal_id = ctx_contact.get("canal_id") or ctx_contact.get("contact_id")
    except Exception:
        canal_id = None

    # 1) Mensaje para el usuario (mini-modelo si está disponible)
    lang = _resolve_error_lang(issue, state)
    if mini_model is not None:
        try:
            texto_usuario = redactar_mensaje_usuario_con_minimodelo(
                state,
                mini_model,
                lang_hint=lang,
            )
        except Exception:
            texto_usuario = ""
    else:
        texto_usuario = ""

    if not texto_usuario:
        if lang.startswith("en"):
            texto_usuario = (
                "We encountered an internal issue and cannot continue safely. "
                "Your request has been escalated to a human support agent."
            )
        else:
            texto_usuario = (
                "Se ha producido un problema interno y no puedo continuar de forma "
                "segura. He derivado tu caso a una persona de soporte humano."
            )

    # 2) Descripción detallada para el operador humano
    mensajes = state.get("messages") or []
    transcript = "\n\n".join(
        f"{m.type.upper()}: {getattr(m, 'content', '')}" for m in mensajes[-10:]
    )

    fecha_ultimo_turno = ((state.get("refs") or {}).get("last_user_turn")) or "desconocida"

    descripcion = (
        "Escalado automático a soporte humano por fallo de orquestación.\n\n"
        f"Motivo técnico: {issue.reason}\n"
        f"Tipo de issue: {issue.kind}\n"
        f"Canal/contacto: {canal_id or 'desconocido'}\n"
        f"Último turno de usuario (hora local del backend): {fecha_ultimo_turno}\n\n"
        "Revisar la sesión completa en el panel (chat_session) con la fecha indicada.\n\n"
        "Últimos mensajes de la sesión:\n"
        f"{transcript}"
    )

    # 3) Persistir help_request con el modelo correcto (HelpRequestCreate + comments)
    hr = crud_help_request.create(
        db,
        HelpRequestCreate(
            session_id=session_id,
            empresa_id=empresa_id,
            user_id=user_id,
            summary="Error interno al procesar la petición del usuario",
            kind="bot_issue",
        ),
    )
    # Añadimos el detalle largo como comments
    crud_help_request.update(
        db,
        help_request_id=hr.id,
        obj=HelpRequestUpdate(comments=descripcion),
    )

    # 3) WHY canónico para este caso de escalado
    why_text = (
        "INTENT=crear | OBJECT=solicitud_ayuda | "
        f"REASON=escalar por error interno | DECISION=no_tool"
    )

    ai_msg = AIMessage(
        content=f"[why] {why_text} [/]\n\n{texto_usuario}",
        additional_kwargs={},  # sin tool_calls
    )

    new_refs = dict(state.get("refs") or {})
    new_refs["help_request_id"] = str(hr.id)
    new_refs["escalado_humano"] = True

    return {
        "messages": [ai_msg],
        "refs": new_refs,
    }
